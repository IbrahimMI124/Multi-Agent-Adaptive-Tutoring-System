import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents.assessment.workbench import WorkbenchAssessment
from app.agents.planner.catalogue import ARCHITECTURE_CATALOGUE, MATERIALS, ArchitectureCatalogue
from app.agents.planner.schemas import BuildInput, BuildRequest, GoalInput, GoalPreview, PreviewRequest
from app.agents.planner.workbench import WorkbenchPlanner
from app.agents.planner.worker import GroundedPlanner
from app.agents.tutor.workbench import WorkbenchTutor
from app.api.learner_app import create_learner_app
from app.contracts.common import References
from app.db.database import OrchestratorDatabase
from app.seed_curriculum import PROPOSAL
from app.services.knowledge_service import MaterialResult
from app.services.llm_service import ChatCompletionsModel, ModelUnavailable

from .component_fixtures import draft_route


class ModelDouble:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.requests = []

    def generate(self, instruction, data, schema):
        self.requests.append((instruction, data, schema))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return json.dumps(response)


def make_planner(model):
    return GroundedPlanner(model, ArchitectureCatalogue(), ARCHITECTURE_CATALOGUE)


def post(client, path, request_id, **payload):
    response = client.post(path, json={"request_id": request_id, **payload})
    assert response.status_code == 200, response.text
    return response.json()


def test_grounded_model_publishes_and_replans_through_learner_api(tmp_path):
    first = draft_route()
    first["courses"][0]["title"] = "Behavioral Contracts for Services"
    replacement = draft_route()
    replacement["courses"][0]["title"] = "Designing Stable Public Interfaces"
    replacement["rationale"] = "Focus the foundation on expectations that stay stable through design changes."
    model = ModelDouble(
        {"question": "Which kind of software design would you like to learn?"},
        {"interpreted_direction": "Contracts and trade-offs", "milestones": ["Justify a design"], "alternatives": []},
        first,
        {"interpreted_direction": "Stable interfaces", "milestones": ["Explain representation independence"]},
        replacement,
    )
    app = create_learner_app(
        OrchestratorDatabase(tmp_path / "learner.db"), {"learner": "test-key"}, make_planner(model),
        WorkbenchTutor(), WorkbenchAssessment(),
    )
    with TestClient(app) as api:
        assert api.post("/auth/session", json={"username": "learner", "password": "test-key"}).status_code == 204
        goal = "Learn to design software systems"
        clarification = post(api, "/goal-previews", "explore", goal=goal)
        assert clarification == {"question": "Which kind of software design would you like to learn?"}
        preview = post(api, "/goal-previews", "clarified", goal=goal, clarifications=["Service interfaces"])
        published = post(api, "/curricula", "publish", preview_id=preview["preview_id"])
        plan = published["curriculum"]["proposal"]
        assert plan["goal"] == goal and plan["direction"] == "Contracts and trade-offs"
        assert plan["courses"][0]["title"] == first["courses"][0]["title"]
        architecture_source = next(m.source for m in MATERIALS if m.source.source_id == "cmu-sei-architecture-tradeoffs")
        assert plan["courses"][1]["objectives"][0]["sources"][0] == architecture_source.model_dump(mode="json")
        assert published["courses"][1]["available"] is False

        updated = post(api, "/goal-previews", "new-goal", goal="Design stable interfaces")
        replanned = post(
            api, "/curricula/1/replan", "replan", reason="Focus on interfaces", updated_preview_id=updated["preview_id"],
        )
        assert replanned["curriculum"]["version"] == 2
        assert replanned["curriculum"]["proposal"]["courses"][0]["title"] == "Designing Stable Public Interfaces"
        assert replanned["revision"]["rationale"] == replacement["rationale"]
        assert not api.get("/curricula/1").json()["active"]
        assert api.get("/curricula/active").json() == replanned
    assert model.requests[1][1]["clarifications"] == ["Service interfaces"]
    assert all("source_id" in source for source in model.requests[2][1]["materials"])
    assert model.requests[-1][1]["reason"] == "Focus on interfaces"


@pytest.mark.parametrize("follow_up", ["yes", "still unsure"])
def test_grounded_familiarity_uses_explicit_answers_and_preserves_full_assessment(tmp_path, follow_up):
    accounts = {"a": "secret-a", "b": "secret-b"}
    preview = {"interpreted_direction": "Interfaces", "milestones": ["Explain contracts"]}
    model = ModelDouble(preview, draft_route(), preview, draft_route())

    def make_app():
        return create_learner_app(
            OrchestratorDatabase(tmp_path / "study.db"), accounts, make_planner(model),
            WorkbenchTutor(), WorkbenchAssessment(),
        )

    def open_course(api, learner):
        assert api.post("/auth/session", json={"username": learner, "password": accounts[learner]}).status_code == 204
        selected = post(api, "/goal-previews", "preview", goal="Software architecture")
        post(api, "/curricula", "publish", preview_id=selected["preview_id"])
        return post(api, "/curricula/1/courses/interface_contracts/sessions", "open", start_as_planned=False)

    app = make_app()
    with TestClient(app) as a, TestClient(app) as b:
        known = open_course(a, "a")
        unsure = open_course(b, "b")
        question = known["familiarity_question"]
        assert question == unsure["familiarity_question"]
        assert question["objective_ids"] == ["spec_parts", "abstraction"]
        assert all(objective.statement in question["prompt"] for objective in PROPOSAL.courses[0].objectives)
        confirmed = post(
            a, f"/sessions/{known['session_id']}/familiarity", "answer-a", question_id=question["id"], answer="All.",
        )
        assert confirmed["skipped_instruction_objective_ids"] == question["objective_ids"]
        assert confirmed["next_action"] == "start_completion_assessment"
        check = post(a, f"/sessions/{known['session_id']}/assessments", "formal")
        assert check["scope"]["objective_ids"] == question["objective_ids"]
        session = f"/sessions/{unsure['session_id']}"
        ambiguous = post(
            b, session+"/familiarity", "answer-b", question_id=question["id"], answer="I'm unsure about 1.",
        )
        follow = ambiguous["familiarity_question"]
        assert follow["id"] != question["id"] and follow["objective_ids"] == ["spec_parts"]
        assert not ambiguous["skipped_instruction_objective_ids"]

    with TestClient(make_app()) as b:
        assert b.post("/auth/session", json={"username": "b", "password": accounts["b"]}).status_code == 204
        assert b.get(session).json()["familiarity_question"] == follow
        response = post(b, session+"/familiarity", "answer-c", question_id=follow["id"], answer=follow_up)
        assert response["familiarity_question"] is None
        assert response["assignment_objective_ids"] == (
            ["abstraction"] if follow_up == "yes" else ["spec_parts", "abstraction"]
        )
        assert response["skipped_instruction_objective_ids"] == (["spec_parts"] if follow_up == "yes" else [])
    assert len(model.requests) == 4


def test_grounded_review_is_derived_from_the_current_completion_grade(tmp_path):
    preview = {"interpreted_direction": "Interfaces", "milestones": ["Explain contracts"]}
    model = ModelDouble(preview, draft_route())
    app = create_learner_app(
        OrchestratorDatabase(tmp_path / "review.db"), {"a": "secret"}, make_planner(model),
        WorkbenchTutor(), WorkbenchAssessment(),
    )
    with TestClient(app) as api:
        assert api.post("/auth/session", json={"username": "a", "password": "secret"}).status_code == 204
        goal = post(api, "/goal-previews", "preview", goal="Software architecture")
        post(api, "/curricula", "publish", preview_id=goal["preview_id"])
        state = post(api, "/curricula/1/courses/interface_contracts/sessions", "open", start_as_planned=True)
        session = f"/sessions/{state['session_id']}"
        post(api, session+"/finish-study", "finish", assignment_revision=state["assignment_revision"])
        attempt = post(api, session+"/assessments", "prepare")
        spec, abstraction = attempt["presentation"]["items"]
        grade = post(api, f"/attempts/{attempt['attempt_id']}/submission", "grade", answers=[
            {"item_id": spec["id"], "text": "The caller must satisfy the precondition. The function guarantees the postcondition.",
             "working": "Apply the obligations to the scenario."},
            {"item_id": abstraction["id"], "text": "", "working": ""},
        ])
        review = api.get(session).json()
        assert not grade["course_complete"] and grade["review_objective_ids"] == ["abstraction"]
        assert review["assignment_objective_ids"] == ["abstraction"]
        assert review["review_guidance"] == [{
            "objective_ids": ["abstraction"],
            "reason": "Review this objective and try a fresh practice task before verification.",
        }]
    assert len(model.requests) == 2


def build_request(**changes):
    return BuildRequest(
        request_id="build", action="build_curriculum", references=References(preview_id="preview"),
        payload=BuildInput(
            preview=GoalPreview(goal="Software design", interpreted_direction="Interfaces", milestones=("Explain contracts",)),
            **({"selected_direction": "Interfaces"} | changes),
        ),
    )


@pytest.mark.parametrize("invalid", ["unapproved", "syllabus_only", "cycle", "disconnected", "missing_reasoning"])
def test_rejects_invalid_or_ungrounded_drafts(invalid):
    draft = draft_route()
    if invalid == "unapproved":
        draft["courses"][0]["objectives"][0]["source_ids"] = ["invented-reference"]
    elif invalid == "syllabus_only":
        draft["courses"][1]["objectives"][0]["source_ids"] = ["cmu-architecture"]
    elif invalid == "cycle":
        draft["prerequisites"].append({
            **draft["prerequisites"][0], "upstream_course_id": "architecture_choices",
            "downstream_course_id": "interface_contracts", "upstream_objective_ids": ["justify_choice"],
        })
    elif invalid == "disconnected":
        draft["milestones"][0]["course_ids"] = ["interface_contracts"]
    else:
        draft["courses"][0]["objectives"][0]["demonstration"]["reasoning_required"] = False
    request = build_request()
    result = make_planner(ModelDouble(draft)).build_curriculum(request)
    assert result.matches(request) and result.output is None
    assert result.issue.code == "invalid_output"


@pytest.mark.parametrize("replace", [False, True], ids=["first-publication", "replacement"])
def test_publication_rejects_missing_reasoning_from_another_planner(tmp_path, replace):
    def missing_reasoning(proposal):
        course, *others = proposal.courses
        objective, *rest = course.objectives
        objective = objective.model_copy(update={
            "demonstration": objective.demonstration.model_copy(update={"reasoning_required": False}),
        })
        return proposal.model_copy(update={
            "courses": (course.model_copy(update={"objectives": (objective, *rest)}), *others),
        })

    class Planner(WorkbenchPlanner):
        def build_curriculum(self, request):
            report = super().build_curriculum(request)
            return report if replace else report.model_copy(update={"output": missing_reasoning(report.output)})

        def replan_curriculum(self, request):
            report = super().replan_curriculum(request)
            return report.model_copy(update={"output": report.output.model_copy(update={
                "proposal": missing_reasoning(report.output.proposal),
            })})

    app = create_learner_app(
        OrchestratorDatabase(tmp_path / "planning.db"), {"learner": "secret"}, Planner(),
        WorkbenchTutor(), WorkbenchAssessment(),
    )
    with TestClient(app) as learner:
        assert learner.post("/auth/session", json={"username": "learner", "password": "secret"}).status_code == 204
        preview = post(learner, "/goal-previews", "preview", goal="Software architecture")
        if replace:
            original = post(learner, "/curricula", "publish", preview_id=preview["preview_id"])
            rejected = learner.post("/curricula/1/replan", json={"request_id": "replace", "reason": "Improve coverage"})
            assert learner.get("/curricula/active").json() == original
        else:
            rejected = learner.post("/curricula", json={"request_id": "publish", "preview_id": preview["preview_id"]})
            assert learner.get("/curricula/active").status_code == 404
        assert rejected.status_code == 502 and rejected.json()["issue"]["code"] == "invalid_output"


def test_respects_requested_source_ids_and_reports_coverage_gaps():
    source = MATERIALS[0].source
    unknown = source.model_copy(update={"source_id": "unapproved"})
    model = ModelDouble({"coverage_gap": "Approved sources cover contracts but not this selected direction."})
    planner = make_planner(model)
    assert planner.build_curriculum(build_request(approved_sources=(unknown,))).issue.code == "insufficient_coverage"
    assert model.requests == []
    request = build_request(approved_sources=(source,))
    assert planner.build_curriculum(request).issue.code == "insufficient_coverage"
    _, data, _ = model.requests[0]
    assert [item["source_id"] for item in data["materials"]] == [source.source_id]


def test_planner_researches_specific_gaps_before_publishing():
    queries = []

    class SearchLibrary:
        def lookup(self, query):
            queries.append(query)
            return MaterialResult(status="found", materials=MATERIALS[:1] if len(queries) == 1 else MATERIALS[1:])

    model = ModelDouble(
        {"coverage_gap": "Need source evidence for architecture comparisons.", "search_topics": ["architecture tradeoff analysis"]},
        draft_route(),
    )
    planner = GroundedPlanner(model, SearchLibrary())
    result = planner.build_curriculum(build_request())
    assert result.issue is None
    assert queries[1].topic == "architecture tradeoff analysis"
    assert len(model.requests) == 2
    first_ids = {entry["source_id"] for entry in model.requests[0][1]["materials"]}
    second_ids = {entry["source_id"] for entry in model.requests[1][1]["materials"]}
    assert first_ids < second_ids


def test_model_timeout_returns_retryable_issue_with_the_same_references():
    request = PreviewRequest(
        request_id="preview", action="preview_goal", references=References(preview_id="p1"),
        payload=GoalInput(goal="Learn software architecture"),
    )
    result = make_planner(ModelDouble(TimeoutError())).preview_goal(request)
    assert result.matches(request) and result.issue.code == "unavailable" and result.issue.retryable


def test_http_model_sends_schema_and_does_not_expose_upstream_error(monkeypatch):
    calls = []

    def respond(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(200, json={"choices": [{"message": {"content": '{"question":"Which area?"}'}}]})
        return httpx.Response(429, text="Untrusted upstream message")

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(httpx, "post", client.post)
        model = ChatCompletionsModel("http://local-model/v1", "planner-test", "test-key", timeout=2, reasoning_effort="low")
        assert model.generate("Interpret the goal.", {"goal": "Architecture"}, {"type": "object"}).startswith("{")
        request = calls[0]
        payload = json.loads(request.content)
        assert request.url.path == "/v1/chat/completions" and request.headers["authorization"] == "Bearer test-key"
        assert payload["model"] == "planner-test" and payload["messages"][1]["role"] == "user"
        assert payload["reasoning_effort"] == "low"
        with pytest.raises(ModelUnavailable) as rejected:
            model.generate("Interpret the goal.", {}, {})
        assert rejected.value.retryable and "Untrusted" not in str(rejected.value)
