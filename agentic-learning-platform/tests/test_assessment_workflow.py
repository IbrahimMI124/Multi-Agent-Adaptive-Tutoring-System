from fastapi.testclient import TestClient

from app.agents.assessment.workbench import WorkbenchAssessment
from app.agents.planner.workbench import WorkbenchPlanner
from app.agents.tutor.workbench import WorkbenchTutor
from app.api.learner_app import create_learner_app
from app.db.database import OrchestratorDatabase

ACCOUNTS = {"a": "test-secret-a", "b": "test-secret-b"}
SPEC = "The caller must satisfy the precondition. The function guarantees the postcondition."
ABSTRACTION = "The interface contract guarantees observable behavior and hides implementation details."
ENTRY = "/curricula/1/courses/interface_contracts/sessions"
SUCCESSOR = "/curricula/1/courses/architecture_choices/sessions"


def app_for(path, worker):
    return create_learner_app(OrchestratorDatabase(path), ACCOUNTS, WorkbenchPlanner(), WorkbenchTutor(), worker)


def sign_in(client, name):
    assert client.post("/auth/session", json={"username": name, "password": ACCOUNTS[name]}).status_code == 204


def post(client, url, request_id, **body):
    response = client.post(url, json={"request_id": request_id, **body})
    assert response.status_code == 200, response.text
    return response.json()


def route(client, *, as_planned=True):
    preview = post(client, "/goal-previews", "goal", goal="Software architecture")
    post(client, "/curricula", "publish", preview_id=preview["preview_id"])
    return post(client, ENTRY, "enter", start_as_planned=as_planned)


def items(attempt):
    return attempt["presentation"]["items"]


def submit_url(attempt):
    return f"/attempts/{attempt['attempt_id']}/submission"


def answer(item, text):
    return {"item_id": item["id"], "text": text, "working": "Apply it to the scenario." if text else ""}


def test_review_verification_and_unlock_via_authenticated_api(tmp_path):
    path = tmp_path / "assessment.db"
    with TestClient(app_for(path, WorkbenchAssessment())) as a:
        sign_in(a, "a")
        state = route(a)
        root = f"/sessions/{state['session_id']}"
        assert a.post(f"{root}/assessments", json={"request_id": "premature"}).status_code == 409
        assert a.post(SUCCESSOR, json={"request_id":"before", "start_as_planned":True}).status_code == 409
        targeted = post(a, root + "/assessments", "target", purpose="targeted_check", objective_ids=["spec_parts"])
        targeted_grade = post(a, submit_url(targeted), "target-submit", answers=[answer(items(targeted)[0], SPEC)])
        assert targeted_grade["outcome"] == "passed" and not targeted_grade["course_complete"]
        assert a.get("/curricula/1").json()["courses"][1]["available"] is False
        assert a.get(root).json()["next_action"] == state["next_action"]
        post(a, root + "/finish-study", "ready", assignment_revision=state["assignment_revision"])

        full = post(a, root + "/assessments", "full")
        assert full["status"] == "open" and full["scope"]["objective_ids"] == ["spec_parts", "abstraction"]
        assert items(full)[0]["prompt"] != items(targeted)[0]["prompt"]
        assert "reference_solution" not in str(full) and "scoring_rules" not in str(full)
        assert a.get(root).json()["active_attempt_id"] == full["attempt_id"]
        assert a.post(root+"/turns", json={"request_id":"blocked", "kind":"start"}).status_code == 409
        assert a.post(root+"/assessments", json={"request_id":"duplicate-purpose"}).status_code == 409
        cookies = dict(a.cookies)

    with TestClient(app_for(path, WorkbenchAssessment()), cookies=cookies) as a, TestClient(
        app_for(path, WorkbenchAssessment())
    ) as b:
        sign_in(b, "b")
        assert a.get(f"/attempts/{full['attempt_id']}").json() == full
        assert b.get(f"/attempts/{full['attempt_id']}").status_code == 404
        frozen = [answer(items(full)[0], SPEC), answer(items(full)[1], "")]
        assert b.post(submit_url(full), json={"request_id": "grade", "answers": frozen}).status_code == 404
        assert a.post(submit_url(full), json={"request_id": "omitted", "answers": frozen[:1]}).status_code == 400
        graded = post(a, submit_url(full), "grade", answers=frozen)
        assert graded["outcome"] == "not_passed" and graded["review_objective_ids"] == ["abstraction"]
        assert post(a, submit_url(full), "grade", answers=list(reversed(frozen))) == graded
        assert not a.get("/curricula/1").json()["courses"][1]["available"]
        review = a.get(root).json()
        assert review["assignment_objective_ids"] == ["abstraction"]
        outside_review = a.post(root+"/assessments", json={
            "request_id": "outside-review", "purpose": "targeted_check", "objective_ids": ["spec_parts"],
        })
        assert outside_review.status_code == 404
        assert post(a, root+"/turns", "review", kind="start")["objective_id"] == "abstraction"
        assert a.post(root+"/finish-study", json={"request_id":"old", "assignment_revision":1}).status_code == 409
        latest = post(a, root+"/finish-study", "reviewed", assignment_revision=review["assignment_revision"])
        assert latest["next_action"] == "start_verification"

        verification = post(a, root+"/assessments", "verify", purpose="post_remediation_verification")
        assert verification["scope"]["completion_series_id"] == full["scope"]["completion_series_id"]
        assert verification["scope"]["objective_ids"] == ["abstraction"]
        assert items(verification)[0]["prompt"] != items(full)[1]["prompt"]
        passed = post(a, submit_url(verification), "verify-submit", answers=[answer(items(verification)[0], ABSTRACTION)])
        assert passed["outcome"] == "passed" and passed["course_complete"]
        roadmap = a.get("/curricula/1").json()["courses"]
        assert roadmap[0]["complete"] and roadmap[1]["available"]
        assert post(a, SUCCESSOR, "after", start_as_planned=True)["course_id"] == "architecture_choices"


def test_all_skipped_can_start_the_same_full_assessment(tmp_path):
    with TestClient(app_for(tmp_path / "assessment.db", WorkbenchAssessment())) as learner:
        sign_in(learner, "a")
        state = route(learner, as_planned=False)
        root = f"/sessions/{state['session_id']}"
        done = post(learner, root+"/familiarity", "known", question_id=state["familiarity_question"]["id"], answer="both")
        assert done["next_action"] == "start_completion_assessment"
        started = post(learner, root+"/assessments", "full")
        assert started["scope"]["objective_ids"] == ["spec_parts", "abstraction"]
        assert not learner.get("/curricula/1").json()["courses"][0]["complete"]


def test_timeouts_preserve_attempt_and_frozen_inputs(tmp_path):
    class TimingWorker(WorkbenchAssessment):
        def __init__(self):
            self.prepare_calls, self.grade_calls = [], []

        def prepare_assessment(self, request):
            self.prepare_calls.append(request)
            if len(self.prepare_calls) == 1:
                raise TimeoutError
            return super().prepare_assessment(request)

        def grade_submission(self, request):
            self.grade_calls.append(request)
            if len(self.grade_calls) == 1:
                raise TimeoutError
            return super().grade_submission(request)

    worker = TimingWorker()
    with TestClient(app_for(tmp_path / "assessment.db", worker)) as learner:
        sign_in(learner, "a")
        state = route(learner)
        root = f"/sessions/{state['session_id']}"
        post(learner, root+"/finish-study", "ready", assignment_revision=state["assignment_revision"])
        pending = post(learner, root+"/assessments", "attempt")
        assert pending["status"] == "preparing" and pending["issue"]["retryable"]
        assert learner.get(root).json()["active_attempt_id"] == pending["attempt_id"]
        opened = post(learner, root+"/assessments", "attempt")
        assert pending["attempt_id"] == opened["attempt_id"] and worker.prepare_calls[0] == worker.prepare_calls[1]
        answers = [answer(items(opened)[0], SPEC), answer(items(opened)[1], ABSTRACTION)]
        grading = post(learner, submit_url(opened), "submission", answers=answers)
        assert grading["status"] == "grading" and grading["issue"]["retryable"]
        assert learner.post(submit_url(opened), json={"request_id":"change", "answers":answers}).status_code == 409
        graded = post(learner, submit_url(opened), "submission", answers=answers)
        assert graded["course_complete"] and worker.grade_calls[0] == worker.grade_calls[1]


def test_inconsistent_worker_grade_is_rejected(tmp_path):
    class InvalidWorker(WorkbenchAssessment):
        def grade_submission(self, request):
            result = super().grade_submission(request)
            return result.model_copy(update={"output": result.output.model_copy(update={"outcome": "passed"})})

    with TestClient(app_for(tmp_path / "assessment.db", InvalidWorker())) as learner:
        sign_in(learner, "a")
        state = route(learner)
        root = f"/sessions/{state['session_id']}"
        post(learner, root+"/finish-study", "ready", assignment_revision=state["assignment_revision"])
        attempt = post(learner, root+"/assessments", "attempt")
        rejected = post(learner, submit_url(attempt), "submission", answers=[answer(i, "") for i in items(attempt)])
        assert rejected["status"] == "failed" and rejected["issue"]["code"] == "invalid_output"
        assert not learner.get("/curricula/1").json()["courses"][1]["available"]
