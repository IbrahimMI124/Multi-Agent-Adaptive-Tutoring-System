import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents.tutor.schemas import Exercise, LearnerInput, Remediation, TeachInput, TeachRequest
from app.agents.tutor.worker import GroundedTutor
from app.contracts.common import References
from app.contracts.models import StudyRecommendation
from app.orchestrator.pedagogy import GUIDED_QUESTIONING
from app.seed_curriculum import CONTRACTS, SPEC_SOURCE
from app.services.knowledge_service import Material, MaterialResult
from app.tutor_runtime import create_app


MATERIAL = Material(
    source=SPEC_SOURCE,
    permitted_excerpt="Practice fixture: the caller establishes the precondition. The operation promises the postcondition.",
)


class Library:
    def __init__(self, status="found", materials=(MATERIAL,)):
        self.result = MaterialResult(status=status, materials=materials)
        self.queries = []

    def lookup(self, query):
        self.queries.append(query)
        return self.result


class Model:
    def __init__(self, draft):
        self.draft = draft
        self.inputs = []

    def generate(self, instruction, data, schema):
        self.inputs.append(data)
        return json.dumps(self.draft)


def turn_draft(**overrides):
    return {
        "reply": "The caller establishes the precondition.",
        "source_ids": [SPEC_SOURCE.source_id],
        "advice": {"action": "continue", "reason": "Work on the assigned objective."},
        **overrides,
    }


@pytest.fixture
def request_turn(context_record):
    from app.agents.learning_context.agent import tutor_snapshot

    objective = CONTRACTS.objectives[0]
    return TeachRequest(
        request_id="request-1", action="teach_turn",
        references=References(curriculum_version=1, course_id=CONTRACTS.id, session_id=context_record.session_id,
                              turn_id="turn-1"),
        payload=TeachInput(
            objective=objective, assignment=(StudyRecommendation(
                course_id=CONTRACTS.id, objective_ids=(objective.id,), action="study", reason="Start here.",
            ),),
            assignment_revision=1, strategy=GUIDED_QUESTIONING,
            context=tutor_snapshot(context_record, frozenset({objective.id})),
            learner_input=LearnerInput(kind="start"), approved_sources=objective.sources,
        ),
    )


def test_tutor_accepts_valid_json_inside_a_single_provider_fence(request_turn):
    class FencedModel:
        def generate(self, *args):
            return "```json\n" + json.dumps(turn_draft()) + "\n```"

    result = GroundedTutor(FencedModel(), Library()).teach_turn(request_turn)
    assert result.issue is None
    assert result.output.reply


@pytest.mark.parametrize("draft", [
    turn_draft(source_ids=["model-invented-reference"]),
    turn_draft(source_ids=[]),
    turn_draft(observations=[{"kind": "demonstrated_practice", "evidence": "fabricated answer"}]),
    turn_draft(instructional=False),
])
def test_rejects_ungrounded_or_fabricated_drafts(request_turn, draft):
    result = GroundedTutor(Model(draft), Library()).teach_turn(request_turn)
    assert result.matches(request_turn)
    assert result.output is None
    assert result.issue.code == "invalid_output" and result.issue.retryable


@pytest.mark.parametrize(("library", "code", "retryable"), [
    (Library(materials=(Material(source=SPEC_SOURCE),)), "target_ungrounded", False),
    (Library(materials=(MATERIAL.model_copy(update={
        "source": SPEC_SOURCE.model_copy(update={"url": "https://example.test/forged"}),
    }),)), "target_ungrounded", False),
    (Library(status="unavailable", materials=()), "unavailable", True),
])
def test_skips_generation_without_verified_excerpts(request_turn, library, code, retryable):
    model = Model(turn_draft())
    result = GroundedTutor(model, library).teach_turn(request_turn)
    assert result.issue.code == code and result.issue.retryable == retryable
    assert model.inputs == []


def test_start_message_can_report_an_explicit_learner_preference(request_turn):
    preference = "Let me try the exercise myself."
    inputs = request_turn.payload.model_copy(update={
        "learner_input": LearnerInput(kind="start", text=preference),
    })
    request_turn = request_turn.model_copy(update={"payload": inputs})
    model = Model(turn_draft(observations=[{"kind": "learner_preference", "evidence": preference}]))
    tutor = GroundedTutor(model, Library())
    result = tutor.teach_turn(request_turn)
    observation, = result.output.observations
    assert observation.kind == "learner_preference"
    assert observation.evidence == preference and observation.assistance is None
    model.draft["observations"][0]["kind"] = "misconception"
    assert tutor.teach_turn(request_turn).issue.code == "invalid_output"


def test_remediation_uses_saved_strategy_and_preserves_exercise(request_turn):
    objective = request_turn.payload.objective
    exercise = Exercise(id="saved", objective_id=objective.id, prompt="Who establishes the precondition?")
    inputs = request_turn.payload.model_copy(update={
        "pending_exercise": exercise,
        "learner_input": LearnerInput(kind="message", text="Could I get a worked example?", different_approach=True),
        "remediation": Remediation(missed_objective_ids=(objective.id,), feedback="Explain who must check the input."),
    })
    request_turn = request_turn.model_copy(update={"payload": inputs})
    draft = turn_draft(
        reply="Think about who supplies the input.",
        practice={"prompt": None, "help": "hinted"},
        observations=[{"kind": "learner_preference", "evidence": "a worked example"}],
        advice={"action": "reconsider_strategy", "strategy_id": "worked_example",
                "reason": "The learner asked for a worked example."},
    )
    model, library = Model(draft), Library()
    result = GroundedTutor(model, library).teach_turn(request_turn)
    assert result.output.pending_exercise == exercise.model_copy(update={"assistance_history": ("hinted",)})
    assert result.output.recommended_next_action.strategy_id == "worked_example"
    assert result.output.observations[0].assistance is None
    assert result.output.source_references == (SPEC_SOURCE,)
    assert model.inputs[0]["remediation_feedback"] == "Explain who must check the input."
    assert model.inputs[0]["strategy"]["instructions"] == GUIDED_QUESTIONING.instructions
    assert model.inputs[0]["pending_exercise"] == {"prompt": exercise.prompt, "assistance_history": []}
    assert library.queries[0].topic == objective.statement
    assert library.queries[0].source_ids == (SPEC_SOURCE.source_id,)
    assert "worked example" not in library.queries[0].model_dump_json()


def test_rejects_wrong_exercise_before_generation(request_turn):
    inputs = request_turn.payload.model_copy(update={
        "learner_input": LearnerInput(kind="exercise_answer", text="The caller", exercise_id="wrong-exercise"),
    })
    model, library = Model(turn_draft()), Library()
    result = GroundedTutor(model, library).teach_turn(request_turn.model_copy(update={"payload": inputs}))
    assert result.issue.code == "invalid_reference"
    assert model.inputs == library.queries == []


def test_assisted_answer_cannot_recommend_advancing(request_turn):
    objective = request_turn.payload.objective
    pending = Exercise(id="saved", objective_id=objective.id, prompt="Who checks first?",
                       assistance_history=("hinted", "worked_example"))
    inputs = request_turn.payload.model_copy(update={
        "pending_exercise": pending,
        "learner_input": LearnerInput(kind="exercise_answer", text="The caller", exercise_id=pending.id),
    })
    request_turn = request_turn.model_copy(update={"payload": inputs})
    observation = {"kind": "demonstrated_practice", "evidence": "The caller"}
    model = Model(turn_draft(
        observations=[observation], practice={"prompt": "What does a caller need to establish in a new scenario?"},
    ))
    tutor = GroundedTutor(model, Library())
    result = tutor.teach_turn(request_turn)
    assert result.output.observations[0].assistance == "worked_example"
    model.draft["advice"]["action"] = "offer_next_objective"
    assert tutor.teach_turn(request_turn).issue.code == "invalid_output"


def test_runtime_retries_resumes_and_offers_advance_after_fresh_practice(tmp_path, monkeypatch):
    objective = CONTRACTS.objectives[0]
    materials = tmp_path / "materials.json"
    materials.write_text(json.dumps({objective.statement: [MATERIAL.model_dump(mode="json")]}))
    accounts = tmp_path / "accounts.json"
    accounts.write_text(json.dumps({"learner": "fixture-password"}))
    for key, value in {
        "LEARNER_DB": str(tmp_path / "learner.sqlite3"), "LEARNER_ACCOUNTS": str(accounts),
        "TUTOR_MATERIALS": str(materials), "TUTOR_BASE_URL": "http://model.test/v1",
        "TUTOR_MODEL": "fixture-model", "TUTOR_API_KEY": "fixture-key", "TUTOR_TIMEOUT_SECONDS": "45",
    }.items():
        monkeypatch.setenv(key, value)

    assisted_answer = "The caller makes sure the input is valid."
    independent_answer = "The caller checks the index before calling. The lookup returns the value at that index."
    responses = iter([
        httpx.ReadTimeout("simulated timeout"),
        turn_draft(practice={"prompt": "What should the caller check first?", "help": "hinted"}),
        turn_draft(
            observations=[{"kind": "demonstrated_practice", "evidence": assisted_answer}],
            practice={"prompt": "What must a caller establish before an indexed lookup, and what is guaranteed?"},
        ),
        turn_draft(
            observations=[{"kind": "demonstrated_practice", "evidence": independent_answer}],
            advice={"action": "offer_next_objective", "reason": "You explained both parts independently."},
        ),
    ])
    model_inputs = []

    def model_request(url, *, headers, timeout, **kwargs):
        assert url == "http://model.test/v1/chat/completions"
        assert timeout == 45
        model_inputs.append(kwargs["json"]["messages"][1]["content"])
        response = next(responses)
        if isinstance(response, Exception):
            raise response
        return httpx.Response(
            200, request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": json.dumps(response)}}]},
        )

    monkeypatch.setattr(httpx, "post", model_request)
    with TestClient(create_app()) as client:
        assert client.post("/auth/session", json={"username": "learner", "password": "fixture-password"}).status_code == 204
        preview = client.post("/goal-previews", json={"request_id": "preview", "goal": "Software architecture"}).json()
        assert client.post("/curricula", json={"request_id": "publish", "preview_id": preview["preview_id"]}).status_code == 200
        opened = client.post(f"/curricula/1/courses/{CONTRACTS.id}/sessions",
                             json={"request_id": "enter", "start_as_planned": True}).json()
        session = f"/sessions/{opened['session_id']}"
        turns = f"{session}/turns"
        start = {"request_id": "start", "kind": "start"}
        outage = client.post(turns, json=start)
        assert outage.status_code == 503 and outage.json()["issue"]["retryable"]
        begun = client.post(turns, json=start)
        assert begun.status_code == 200, begun.text
        assert client.post(turns, json=start).json() == begun.json()
        assert model_inputs[0] == model_inputs[1]
        hinted = begun.json()["pending_exercise"]
        assert begun.json()["source_references"] == [SPEC_SOURCE.model_dump(mode="json")]
        assert hinted["assistance_history"] == ["hinted"]
        assert client.get(session).json()["pending_exercise"] == hinted

        practice = client.post(turns, json={
            "request_id": "assisted", "kind": "exercise_answer", "text": assisted_answer, "exercise_id": hinted["id"],
        })
        assert practice.status_code == 200, practice.text
        unaided = practice.json()["pending_exercise"]
        assert unaided["id"] != hinted["id"] and unaided["assistance_history"] == []
        assert practice.json()["advance_suggestion"] is None

        ready = client.post(turns, json={
            "request_id": "independent", "kind": "exercise_answer", "text": independent_answer,
            "exercise_id": unaided["id"],
        })
        assert ready.status_code == 200, ready.text
        assert ready.json()["advance_suggestion"]["objective_id"] == objective.id
        assert ready.json()["pending_exercise"] is None
        assert client.get(session).json()["objective_id"] == objective.id
        advanced = client.post(f"{session}/advance-objective", json={
            "request_id": "advance", "objective_id": objective.id, "assignment_revision": opened["assignment_revision"],
        })
        assert advanced.status_code == 200, advanced.text
        assert advanced.json()["objective_id"] == CONTRACTS.objectives[1].id
