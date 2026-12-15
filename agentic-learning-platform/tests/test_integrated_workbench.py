"""Exercise the Planner, Tutor, and Assessment together at the learner API."""

import json
from datetime import date
from hashlib import sha256

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import learner_app
from app.agents.planner.catalogue import ARCHITECTURE_CATALOGUE, MATERIALS, ArchitectureCatalogue
from app.assessment_demo import DEMO_EXCERPTS
from app.seed_curriculum import PROPOSAL
from app.workbench import create_app
from .component_fixtures import draft_route

ENTRY = "/curricula/1/courses/interface_contracts/sessions"
SUCCESSOR = "/curricula/1/courses/architecture_choices/sessions"
ANSWER = {
    "spec_parts": "The caller has an obligation before the call, and the operation promises a result on return.",
    "abstraction": "The documented behavior stays the same even though the implementation changes.",
}
FACT_ONLY_ANSWER = "The transit schedule should still display the same documented result."


def configure_workers(tmp_path, monkeypatch, *, omitted_objective=None):
    accounts = tmp_path / "accounts.json"
    accounts.write_text(json.dumps({"learner": "synthetic", "other": "synthetic"}))
    approved = {material.source.source_id: material.source for material in MATERIALS}
    materials = tmp_path / "materials.json"
    materials.write_text(json.dumps({
        objective.statement: [{
            "source": approved[
                "cmu-sei-architecture-tradeoffs" if source.source_id == "cmu-architecture" else source.source_id
            ].model_dump(mode="json"),
            "permitted_excerpt": DEMO_EXCERPTS[objective.id],
        } for source in objective.sources]
        for course in PROPOSAL.courses for objective in course.objectives
        if objective.id != omitted_objective
    }))
    review = tmp_path / "review.json"
    review.write_text(json.dumps({
        "decision": "approved", "purpose": "teaching_materials", "reviewer": "Fixture reviewer",
        "notes": "Synthetic material for the integration test only.", "reviewed_on": date.today().isoformat(),
        "sha256": sha256(materials.read_bytes()).hexdigest(),
    }))
    for key, value in {
        "LEARNER_DB": str(tmp_path / "learner.db"), "LEARNER_ACCOUNTS": str(accounts),
        "TUTOR_MATERIALS": str(materials), "TUTOR_TIMEOUT_SECONDS": "40",
        "ASSESSMENT_MATERIALS": str(materials), "ASSESSMENT_MATERIALS_REVIEW": str(review),
        "ASSESSMENT_REQUIRE_REVIEWED_MATERIALS": "1", "ASSESSMENT_TIMEOUT_SECONDS": "55",
        "PLANNER_TIMEOUT_SECONDS": "60",
    }.items():
        monkeypatch.setenv(key, value)
    for role in ("PLANNER", "TUTOR", "ASSESSMENT"):
        monkeypatch.setenv(f"{role}_BASE_URL", "http://model.test/v1")
        monkeypatch.setenv(f"{role}_API_KEY", "fixture")
        monkeypatch.setenv(f"{role}_MODEL", role.lower())
    # These fixtures exercise existing courses with pinned formal assessment sources.
    # The live search path uses a separate integration test.
    class FixtureSearch:
        def __init__(self, endpoint):
            pass

        def lookup(self, query):
            fixture = ARCHITECTURE_CATALOGUE.model_copy(update={"source_ids": query.source_ids})
            return ArchitectureCatalogue().lookup(fixture)

    monkeypatch.setenv("TEACHING_SEARCH_URL", "http://search.test/search")
    monkeypatch.setattr("app.workbench.WebTeachingLibrary", FixtureSearch)


def test_default_planner_reports_unsupported_goals_through_librechat_actions(tmp_path, monkeypatch):
    accounts = tmp_path / "accounts.json"
    accounts.write_text(json.dumps({"learner": "synthetic"}))
    monkeypatch.setenv("LEARNER_ACCOUNTS", str(accounts))
    monkeypatch.setenv("LEARNER_DB", str(tmp_path / "learner.db"))
    for worker in ("PLANNER", "TUTOR", "ASSESSMENT"):
        monkeypatch.delenv(f"{worker}_BASE_URL", raising=False)

    with TestClient(create_app()) as learner:
        sign_in(learner, "learner")
        for request_id, goal, clarifications in (
            ("off-topic", "I want to learn small language models.", []),
            ("refined", "I want to learn small language models.", ["I am interested in model compression."]),
            ("changed-focus", "Learn software architecture", ["I am interested in model compression."]),
        ):
            result = post(learner, "/actions/goal-previews", request_id, goal=goal, clarifications=clarifications)
            assert result["http_status"] == 422
            assert result["issue"]["code"] == "insufficient_coverage"
            assert not result["issue"]["retryable"]
            assert "preview_id" not in result and "preview" not in result

        preview = post(
            learner, "/actions/goal-previews", "publishable",
            goal="I want to learn software architecture. Preview a learning plan for me.",
            clarifications=["Interface contracts"],
        )
        roadmap = post(learner, "/actions/curricula", "publish", preview_id=preview["preview_id"])
        assert [course["course"]["title"] for course in roadmap["courses"]] == [
            "Interface Contracts", "Architecture Choices",
        ]


@pytest.mark.parametrize("page_available", [False, True])
def test_web_discovery_publishes_and_starts_tutoring_on_a_new_topic(tmp_path, monkeypatch, page_available):
    accounts = tmp_path / "web-accounts.json"
    accounts.write_text(json.dumps({"learner": "synthetic"}))
    monkeypatch.setenv("LEARNER_ACCOUNTS", str(accounts))
    monkeypatch.setenv("LEARNER_DB", str(tmp_path / "web-learner.db"))
    monkeypatch.setenv("TEACHING_SEARCH_URL", "http://search.test/search")
    monkeypatch.delenv("ASSESSMENT_BASE_URL", raising=False)
    monkeypatch.delenv("TUTOR_MATERIALS", raising=False)
    for role in ("PLANNER", "TUTOR"):
        monkeypatch.setenv(f"{role}_BASE_URL", "http://model.test/v1")
        monkeypatch.setenv(f"{role}_API_KEY", "fixture")
        monkeypatch.setenv(f"{role}_MODEL", role.lower())

    lecture = "https://cs.example.edu/lectures/quantization"
    tutorial = "https://framework.example.org/docs/quantization"
    searches = []
    reads = []

    def read_page(url, _topic):
        reads.append(url)
        if page_available and url == lecture:
            return "Quantize weights by mapping each to the nearest level on a scale and tracking round-off."
        return None

    monkeypatch.setattr("app.services.web_teaching_library.read_public_excerpt", read_page)

    def search(url, *, params, timeout):
        assert url == "http://search.test/search"
        assert params["format"] == "json"
        assert "quantization" in params["q"].lower()
        searches.append(params["q"])
        return httpx.Response(200, request=httpx.Request("GET", url), json={"results": [
            {"url": tutorial, "title": "Quantization tutorial", "content": "Compare peak memory before and after quantization."},
            {"url": lecture, "title": "Quantization lecture", "content": "Map weights to fewer bits using a scale."},
            {"url": lecture + "#intro", "title": "Duplicate", "content": "Another snippet for the same lecture."},
            {"url": "http://127.0.0.1/admin", "title": "Local", "content": "Ignore this result."},
        ]})

    def model(url, **kwargs):
        request = kwargs["json"]
        payload = json.loads(request["messages"][1]["content"])
        if request["model"] == "tutor":
            assert len(payload["materials"]) == 1
            expected = "public page excerpt" if page_available else "web search excerpt"
            assert set(payload["material_kinds"].values()) == {expected}
            draft = {"reply": "Quantization represents weights using fewer bits.",
                     "source_ids": list(payload["materials"]),
                     "advice": {"action": "continue", "reason": "Practise the concept."}}
        elif "materials" not in payload:
            assert "architecture" not in payload["source_scope"].lower()
            draft = {"interpreted_direction": "Compare quantization for small language models",
                     "milestones": ["Explain weight quantization"]}
        else:
            top, fallback = payload["materials"]
            assert (top["source_priority"], fallback["source_priority"]) == (1, 2)
            assert top["institution"] == "cs.example.edu"
            course = draft_route()["courses"][0]
            course["title"] = "Small Language Model Quantization"
            course["outcomes"][0]["statement"] = "Explain weight quantization"
            course["topics"][0]["title"] = "Weight quantization"
            course["objectives"] = course["objectives"][:1]
            course["objectives"][0]["statement"] = "Explain weight quantization"
            for record in (course, *course["topics"], *course["objectives"]):
                record["source_ids"] = [top["source_id"]]
            draft = {"courses": [course], "milestones": [
                {"id": "quantization", "description": "Explain weight quantization", "course_ids": [course["id"]]},
            ]}
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "choices": [{"message": {"content": json.dumps(draft)}}],
        })

    monkeypatch.setattr(httpx, "get", search)
    monkeypatch.setattr(httpx, "post", model)
    with TestClient(create_app()) as learner:
        sign_in(learner, "learner")
        preview = post(learner, "/actions/goal-previews", "web-preview", goal="Plan for small language models")
        assert searches == []
        roadmap = post(learner, "/actions/curricula", "web-publish", preview_id=preview["preview_id"])
        course = roadmap["courses"][0]["course"]
        assert course["objectives"][0]["sources"][0]["url"] == lecture
        opened = post(learner, f"/actions/curricula/1/courses/{course['id']}/sessions", "web-open", start_as_planned=True)
        taught = post(learner, f"/actions/sessions/{opened['session_id']}/turns", "web-start", kind="start")
        assert taught["source_references"][0]["url"] == lecture
        expected = "public page excerpt" if page_available else "web search excerpt"
        assert tuple(taught["source_use"].values()) == (expected,)
        assert len(searches) == (3 if page_available else 4)
        assert any(text.startswith("Explain weight quantization ") for text in searches[:3])
        assert reads.count(lecture) == 2
        if not page_available:
            assert searches[-1].startswith("site:cs.example.edu ")

        path = f"/sessions/{opened['session_id']}"
        saved_turn, = learner.get(path).json()["recent_turns"]
        assert saved_turn["source_references"] == taught["source_references"]
        assert saved_turn["source_use"] == taught["source_use"]
        assert saved_turn["handoff"]["supplied_source_count"] == 1
        assert learner.get(path + "/transcript", params={"before": saved_turn["turn_id"]}).json() == {
            "turns": [], "next_before": None,
        }
        learner.cookies.clear()
        assert learner.get(path + "/transcript", params={"before": saved_turn["turn_id"]}).status_code == 401


def assessment_draft(payload):
    purpose = payload["scope"]["purpose"]
    prompts = {
        "spec_parts": "For a withdrawal from a bank account, identify each party's obligation.",
        "abstraction": "A queue moves its storage to another data structure. What guarantee survives?",
    }
    if purpose == "post_remediation_verification":
        prompts["abstraction"] = "A transit schedule app changes its search algorithm. Explain which results users may rely on."
    refs = payload["references"]
    items = []
    for objective in payload["objectives"]:
        oid = objective["id"]
        item_id = f"{refs['attempt_id']}:{oid}"
        material = payload["materials"][oid][0]
        reasoning = {
            "id": f"{item_id}:criterion", "objective_id": oid, "method": "rubric",
            "required": True, "reasoning_required": True,
            "scoring_rules": ["Connect the contract to the given scenario."], "public_expectation_indexes": [0],
        }
        criteria = [reasoning]
        if purpose == "post_remediation_verification":
            criteria.append({
                **reasoning, "id": f"{item_id}:fact", "reasoning_required": False,
                "scoring_rules": ["Identify the documented result."],
            })
        items.append({
            "presentation": {
                "id": item_id, "prompt": prompts[oid], "format": "short_answer",
                "instructions": "Explain your reasoning.", "reasoning_required": True,
                "success_expectations": ["Identify and explain an observable promise."],
            },
            "criteria": criteria,
            "reference_solution": ANSWER[oid], "source_references": [material["source"]],
            "permitted_excerpts": [material["permitted_excerpt"]],
        })
    return {
        "presentation": {"instructions": "Answer each question.", "items": [i["presentation"] for i in items]},
        "snapshot": {
            **{key: refs[key] for key in ("attempt_id", "curriculum_version", "course_id")},
            "scope": payload["scope"], "policy": payload["policy"], "instruction_versions": ["test"],
            "items": items,
        },
    }


class ScriptedProvider:
    def __init__(self, *, reject_first_grade=False):
        self.calls = {"planner": [], "tutor": [], "assessment": []}
        self.reject_first_grade = reject_first_grade

    def respond(self, url, *, headers, timeout, **kwargs):
        assert url == "http://model.test/v1/chat/completions"
        request = kwargs["json"]
        role = request["model"]
        assert timeout == {"planner": 60, "tutor": 40, "assessment": 55}[role]
        payload = json.loads(request["messages"][1]["content"])
        self.calls[role].append(payload)
        match role:
            case "planner":
                result = draft_route() if "materials" in payload else {
                    "interpreted_direction": "Interfaces and trade-offs", "milestones": ["Explain contracts"],
                }
            case "tutor":
                result = self.teach(payload)
            case "assessment":
                result = self.assess(payload)
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "choices": [{"message": {"content": json.dumps(result)}}],
        })

    def teach(self, payload):
        turn_number = len(self.calls["tutor"])
        if turn_number == 1:
            raise httpx.ReadTimeout("Synthetic Tutor timeout")
        result = {
            "reply": "Describe what the caller can observe.", "source_ids": list(payload["materials"]),
            "advice": {"action": "continue", "reason": "Practise the objective."},
        }
        if turn_number in (2, 3, 5):
            result["practice"] = {
                "prompt": {
                    2: "When a stack changes storage, check the observable order of operations.",
                    3: "If a booking tool changes its indexing, what can a traveller verify?",
                    5: "For an email filter rewritten internally, explain what users can count on.",
                }[turn_number],
            }
        if turn_number == 2:
            result["practice"]["help"] = "hinted"
        if turn_number in (3, 4):
            result["observations"] = [{
                "kind": "demonstrated_practice", "evidence": payload["learner_input"]["text"],
            }]
        if turn_number == 4:
            result["advice"]["action"] = "offer_next_objective"
        return result

    def assess(self, payload):
        if "materials" in payload:
            return assessment_draft(payload)
        if self.reject_first_grade:
            self.reject_first_grade = False
            return {"judgments": []}
        return {"judgments": [{
            "item_id": entry["answer"]["item_id"], "criterion_id": entry["criterion"]["id"],
            "objective_id": entry["criterion"]["objective_id"],
            "outcome": (
                "partially_met" if entry["criterion"]["reasoning_required"]
                and entry["answer"]["text"] == FACT_ONLY_ANSWER else "met"
            ),
            "rationale": "Private grading rationale.", "answer_ref": entry["answer"]["item_id"],
        } for entry in payload["criteria"]]}


def post(client, path, request_id, expected=200, **body):
    response = client.post(path, json={"request_id": request_id, **body})
    assert response.status_code == expected, response.text
    return response.json()


def sign_in(client, learner):
    assert client.post("/auth/session", json={"username": learner, "password": "synthetic"}).status_code == 204


@pytest.mark.parametrize(("retry_grade", "verification_answer"), [
    (False, ANSWER["abstraction"]),
    (True, ANSWER["abstraction"]),
    (False, FACT_ONLY_ANSWER),
], ids=["first-grade-valid", "retry-invalid-grade", "verification-needs-reasoning"])
def test_all_workers_share_the_saved_learner_workflow(tmp_path, monkeypatch, retry_grade, verification_answer):
    configure_workers(tmp_path, monkeypatch)
    model = ScriptedProvider(reject_first_grade=retry_grade)
    monkeypatch.setattr(httpx, "post", model.respond)

    with TestClient(create_app()) as learner:
        sign_in(learner, "learner")
        preview = post(learner, "/goal-previews", "preview", goal="Software architecture")
        roadmap = post(learner, "/curricula", "publish", preview_id=preview["preview_id"])
        assert [course["available"] for course in roadmap["courses"]] == [True, False]
        post(learner, SUCCESSOR, "blocked", expected=409, start_as_planned=True)
        opened = post(learner, ENTRY, "open", start_as_planned=False)
        session = f"/sessions/{opened['session_id']}"
        question = opened["familiarity_question"]
        studied = post(learner, session + "/familiarity", "known", question_id=question["id"], answer="1")
        assert studied["skipped_instruction_objective_ids"] == ["spec_parts"]
        assert studied["assignment_objective_ids"] == ["abstraction"]

        turns = session + "/turns"
        outage = post(learner, turns, "start", expected=503, kind="start")
        assert outage["issue"]["retryable"]
        start = post(learner, turns, "start", kind="start")
        assert post(learner, turns, "start", kind="start") == start
        assert model.calls["tutor"][0] == model.calls["tutor"][1]
        hinted = start["pending_exercise"]
        assert hinted["assistance_history"] == ["hinted"]
        assert learner.get(session).json()["pending_exercise"] == hinted
        practice = post(learner, turns, "assisted", kind="exercise_answer", exercise_id=hinted["id"],
                        text="Only the observable promise is guaranteed.")
        unaided = practice["pending_exercise"]
        assert practice["advance_suggestion"] is None
        assert unaided["id"] != hinted["id"] and unaided["assistance_history"] == []
        ready = post(learner, turns, "independent", kind="exercise_answer", exercise_id=unaided["id"],
                     text=ANSWER["abstraction"])
        assert ready["advance_suggestion"]["objective_id"] == "abstraction"
        advanced = post(learner, session + "/advance-objective", "advance", objective_id="abstraction",
                        assignment_revision=studied["assignment_revision"])
        post(learner, session + "/finish-study", "finish", assignment_revision=advanced["assignment_revision"])
        completion = post(learner, session + "/assessments", "completion")
        assert completion["scope"]["objective_ids"] == ["spec_parts", "abstraction"]
        assert "reference_solution" not in json.dumps(completion)
        spec, abstraction = completion["presentation"]["items"]
        answers = [{"item_id": spec["id"], "text": ANSWER["spec_parts"]}, {"item_id": abstraction["id"], "text": ""}]
        submission = f"/attempts/{completion['attempt_id']}/submission"
        grade = post(learner, submission, "submit", answers=answers)
        if retry_grade:
            assert grade["status"] == "grading" and grade["issue"]["retryable"]
            assert grade["outcome"] is None
            grade = post(learner, f"/attempts/{completion['attempt_id']}/retry", "retry-grade")
            assert model.calls["assessment"][-1] == model.calls["assessment"][-2]
        assert grade["outcome"] == "not_passed" and grade["review_objective_ids"] == ["abstraction"]
        assert not grade["course_complete"] and "Private grading rationale." not in json.dumps(grade)
        assert post(learner, submission, "submit", answers=list(reversed(answers))) == grade

    with TestClient(create_app()) as learner, TestClient(create_app()) as other:
        sign_in(learner, "learner")
        sign_in(other, "other")
        assert other.get(session).status_code == 404
        review = learner.get(session).json()
        assert review["assessment_attempt_ids"] == [completion["attempt_id"]]
        assert review["review_guidance"] == [{
            "objective_ids": ["abstraction"],
            "reason": "Review this objective and try a fresh practice task before verification.",
        }]
        taught = post(learner, turns, "review-start", kind="start")
        assert taught["objective_id"] == "abstraction"
        assert model.calls["tutor"][-1]["remediation_feedback"] == grade["feedback"]
        post(learner, session + "/finish-study", "review-finished", assignment_revision=review["assignment_revision"])
        verify = post(learner, session + "/assessments", "verify", purpose="post_remediation_verification")
        assert verify["status"] == "open", verify["issue"]
        assert verify["scope"]["objective_ids"] == ["abstraction"]
        assert verify["scope"]["completion_series_id"] == completion["scope"]["completion_series_id"]
        fresh, = verify["presentation"]["items"]
        assert fresh["prompt"] not in {abstraction["prompt"], taught["pending_exercise"]["prompt"]}
        result = post(learner, f"/attempts/{verify['attempt_id']}/submission", "verify-submit",
                      answers=[{"item_id": fresh["id"], "text": verification_answer}])
        assert len(model.calls["assessment"][-1]["criteria"]) == 2
        if verification_answer == FACT_ONLY_ANSWER:
            assert result["outcome"] == "not_passed" and not result["course_complete"]
            assert result["objective_evidence"][0]["status"] == "partial"
            assert result["review_objective_ids"] == ["abstraction"]
            assert not learner.get("/curricula/active").json()["courses"][1]["available"]
        else:
            assert result["outcome"] == "passed" and result["course_complete"]
            assert post(learner, SUCCESSOR, "unlocked", start_as_planned=True)["course_id"] == "architecture_choices"
    assert {role: len(calls) for role, calls in model.calls.items()} == {
        "planner": 2, "tutor": 5, "assessment": 5 if retry_grade else 4,
    }


def test_missing_published_material_blocks_teaching_and_assessment(tmp_path, monkeypatch):
    configure_workers(tmp_path, monkeypatch, omitted_objective="abstraction")
    # Model an objective outside the catalogue's teaching coverage.
    monkeypatch.setattr("app.tutor_runtime.MATERIALS", ())
    model = ScriptedProvider()
    monkeypatch.setattr(httpx, "post", model.respond)
    with TestClient(create_app()) as learner:
        sign_in(learner, "learner")
        preview = post(learner, "/goal-previews", "preview", goal="Software architecture")
        post(learner, "/curricula", "publish", preview_id=preview["preview_id"])
        opened = post(learner, ENTRY, "open", start_as_planned=False)
        session = f"/sessions/{opened['session_id']}"
        assigned = post(learner, session + "/familiarity", "known",
                        question_id=opened["familiarity_question"]["id"], answer="1")
        turn = learner.post(session + "/turns", json={"request_id": "begin", "kind": "start"})
        assert turn.status_code >= 400 and turn.json()["issue"]["code"] == "target_ungrounded"
        assert learner.get(session).json()["pending_exercise"] is None
        post(learner, session + "/finish-study", "finished", assignment_revision=assigned["assignment_revision"])
        attempt = post(learner, session + "/assessments", "completion")
        assert attempt["status"] == "failed" and attempt["presentation"] is None
        assert attempt["issue"]["affected_refs"] == ["abstraction"]
        assert not learner.get("/curricula/active").json()["courses"][1]["available"]
    assert model.calls["tutor"] == model.calls["assessment"] == []


def test_generated_objective_can_start_without_tutor_material_file(tmp_path, monkeypatch):
    configure_workers(tmp_path, monkeypatch)
    monkeypatch.delenv("TUTOR_MATERIALS")
    route = draft_route()
    statement = "Explain what callers can rely on when a task tracker changes its storage."
    route["courses"][0]["objectives"][0]["statement"] = statement
    monkeypatch.setattr(f"{__name__}.draft_route", lambda: route)
    model = ScriptedProvider()
    monkeypatch.setattr(httpx, "post", model.respond)

    with TestClient(create_app()) as learner:
        sign_in(learner, "learner")
        preview = post(learner, "/actions/goal-previews", "preview", goal="Software architecture")
        post(learner, "/actions/curricula", "publish", preview_id=preview["preview_id"])
        opened = post(learner, "/actions" + ENTRY, "open", start_as_planned=True)
        path = f"/actions/sessions/{opened['session_id']}/turns"
        outage = post(learner, path, "start", kind="start")
        assert outage["http_status"] == 503 and outage["issue"]["retryable"]
        taught = post(learner, path, "start", kind="start")
        assert taught["reply"] and taught["source_references"]
        assert model.calls["tutor"][-1]["objective"]["statement"] == statement
        assert set(model.calls["tutor"][-1]["material_kinds"].values()) == {"approved catalogue summary"}


def test_librechat_actions_preserve_safe_errors_and_ownership(tmp_path, monkeypatch):
    configure_workers(tmp_path, monkeypatch)
    model = ScriptedProvider()
    monkeypatch.setattr(httpx, "post", model.respond)
    app = create_app()
    with TestClient(app) as learner, TestClient(app) as other:
        unauthenticated = other.get("/actions/curricula/active")
        assert unauthenticated.status_code == 200
        assert unauthenticated.json()["http_status"] == 401
        assert other.get("/curricula/active").status_code == 401
        sign_in(learner, "learner")
        sign_in(other, "other")
        preview = post(learner, "/goal-previews", "preview", goal="Software architecture")
        post(learner, "/curricula", "publish", preview_id=preview["preview_id"])
        blocked = post(learner, "/actions" + SUCCESSOR, "blocked", start_as_planned=True)
        assert blocked["http_status"] == 409 and blocked["issue"]["affected_refs"] == ["interface_contracts"]
        opened = post(learner, ENTRY, "open", start_as_planned=True)
        path = f"/sessions/{opened['session_id']}"
        denied = other.get("/actions" + path).json()
        missing = other.get("/actions/sessions/unknown").json()
        assert denied == missing and denied["http_status"] == 404
        assert other.get(path).status_code == 404


@pytest.mark.parametrize("overlap", ["unrelated", "same", "shared"])
def test_assessment_checks_prompt_history_for_each_items_objectives(tmp_path, monkeypatch, overlap):
    prior_prompt = "A queue switches its storage to a table. What can callers expect under its published contract?"

    class HistoryProvider(ScriptedProvider):
        def assess(self, payload):
            result = super().assess(payload)
            if "snapshot" not in result:
                return result
            items = result["snapshot"]["items"]
            if payload["scope"]["purpose"] == "targeted_check" or overlap == "same":
                target = items[0]
            else:
                target = items[1]
            if payload["scope"]["purpose"] == "course_completion" and overlap == "shared":
                other = items.pop(0)
                for field in ("criteria", "source_references", "permitted_excerpts"):
                    target[field].extend(other[field])
            target["presentation"]["prompt"] = prior_prompt
            result["presentation"]["items"] = [item["presentation"] for item in items]
            return result

    configure_workers(tmp_path, monkeypatch)
    model = HistoryProvider()
    monkeypatch.setattr(httpx, "post", model.respond)
    with TestClient(create_app()) as learner:
        sign_in(learner, "learner")
        preview = post(learner, "/goal-previews", "preview", goal="Software architecture")
        post(learner, "/curricula", "publish", preview_id=preview["preview_id"])
        opened = post(learner, ENTRY, "open", start_as_planned=True)
        session = f"/sessions/{opened['session_id']}"
        targeted = post(learner, session+"/assessments", "targeted",
                        purpose="targeted_check", objective_ids=["spec_parts"])
        previous, = targeted["presentation"]["items"]
        post(learner, f"/attempts/{targeted['attempt_id']}/submission", "target-submit",
             answers=[{"item_id": previous["id"], "text": ANSWER["spec_parts"]}])
        post(learner, session+"/finish-study", "finish", assignment_revision=opened["assignment_revision"])
        attempt = post(learner, session+"/assessments", "completion")
        if overlap == "unrelated":
            assert attempt["status"] == "open", attempt["issue"]
            assert attempt["presentation"]["items"][1]["prompt"] == previous["prompt"]
        else:
            assert attempt["status"] == "preparing" and attempt["issue"]["retryable"]
            assert "too similar" in attempt["issue"]["reason"]
        assert prior_prompt not in json.dumps(model.calls["assessment"][-1]["exclusions"])
        assert "prior_prompts_by_objective" not in model.calls["assessment"][-1]["exclusions"]


@pytest.mark.parametrize(("enabled", "search", "expected_leases"), [
    ((), False, [30]),
    (("planner",), True, [30, 146]),
    (("tutor",), True, [58]),
    (("assessment",), True, [65]),
    (("planner", "tutor", "assessment"), True, [65, 146]),
    (("planner", "tutor", "assessment"), False, [65, 70]),
])
def test_worker_deadlines_preserve_standalone_and_combined_runtime(tmp_path, monkeypatch, enabled, search, expected_leases):
    configure_workers(tmp_path, monkeypatch)
    if not search:
        monkeypatch.delenv("TEACHING_SEARCH_URL")
    for role in ("planner", "tutor", "assessment"):
        if role not in enabled:
            monkeypatch.delenv(f"{role.upper()}_BASE_URL")

    leases = []

    class RecordingRepository(learner_app.CurriculumRepository):
        def __init__(self, database, *, lease_seconds):
            leases.append(lease_seconds)
            super().__init__(database, lease_seconds=lease_seconds)

    monkeypatch.setattr(learner_app, "CurriculumRepository", RecordingRepository)
    create_app()
    assert leases == expected_leases
