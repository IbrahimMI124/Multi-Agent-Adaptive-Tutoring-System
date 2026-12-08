from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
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
        evidence, = targeted_grade["objective_evidence"]
        assert evidence["item_count"] == 1 and "one item" in evidence["coverage_note"]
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
        assert pending["next_action"] == "retry_assessment"
        assert learner.get(root).json()["active_attempt_id"] == pending["attempt_id"]
        attempt_path = f"/attempts/{pending['attempt_id']}"
        opened = post(learner, attempt_path+"/retry", "retry-preparation")
        assert pending["attempt_id"] == opened["attempt_id"] and worker.prepare_calls[0] == worker.prepare_calls[1]
        assert post(learner, root+"/assessments", "attempt") == opened
        answers = [answer(items(opened)[0], SPEC), answer(items(opened)[1], ABSTRACTION)]
        grading = post(learner, submit_url(opened), "submission", answers=answers)
        assert grading["status"] == "grading" and grading["issue"]["retryable"]
        assert learner.post(attempt_path+"/abandon", json={"request_id": "too-late"}).status_code == 409
        assert learner.post(submit_url(opened), json={"request_id":"change", "answers":answers}).status_code == 409
        assert post(learner, attempt_path+"/retry", "retry-preparation") == grading
        assert len(worker.grade_calls) == 1
        graded = post(learner, attempt_path+"/retry", "retry-grading")
        assert graded["course_complete"] and worker.grade_calls[0] == worker.grade_calls[1]
        assert post(learner, attempt_path+"/retry", "retry-grading") == graded
        assert post(learner, submit_url(opened), "submission", answers=answers) == graded
        assert len(worker.grade_calls) == 2


@pytest.mark.parametrize("damage", ["wrong_outcome", "wrong_answer_reference"])
def test_inconsistent_worker_grade_is_rejected(tmp_path, damage):
    class InvalidWorker(WorkbenchAssessment):
        def grade_submission(self, request):
            result = super().grade_submission(request)
            grade = result.output
            if damage == "wrong_outcome":
                grade = grade.model_copy(update={"outcome": "passed"})
            else:
                first, second = grade.judgments
                wrong = first.model_copy(update={"answer_ref": second.answer_ref})
                grade = grade.model_copy(update={"judgments": (wrong, second)})
            return result.model_copy(update={"output": grade})

    with TestClient(app_for(tmp_path / "assessment.db", InvalidWorker())) as learner:
        sign_in(learner, "a")
        state = route(learner)
        root = f"/sessions/{state['session_id']}"
        post(learner, root+"/finish-study", "ready", assignment_revision=state["assignment_revision"])
        attempt = post(learner, root+"/assessments", "attempt")
        rejected = post(learner, submit_url(attempt), "submission", answers=[answer(i, "") for i in items(attempt)])
        assert rejected["status"] == "failed" and rejected["issue"]["code"] == "invalid_output"
        assert not learner.get("/curricula/1").json()["courses"][1]["available"]


def test_retry_after_interrupted_grading_and_restart(tmp_path):
    class InterruptedWorker(WorkbenchAssessment):
        def grade_submission(self, request):
            self.interrupted_request = request
            raise RuntimeError("Worker was interrupted after submission was saved")

    class RecordingWorker(WorkbenchAssessment):
        def grade_submission(self, request):
            self.resumed_request = request
            return super().grade_submission(request)

    path = tmp_path / "assessment.db"
    interrupted = InterruptedWorker()
    with TestClient(app_for(path, interrupted), raise_server_exceptions=False) as learner:
        sign_in(learner, "a")
        state = route(learner)
        session = f"/sessions/{state['session_id']}"
        post(learner, session+"/finish-study", "ready", assignment_revision=state["assignment_revision"])
        opened = post(learner, session+"/assessments", "attempt")
        answers = [answer(items(opened)[0], SPEC), answer(items(opened)[1], ABSTRACTION)]
        assert learner.post(submit_url(opened), json={"request_id": "frozen", "answers": answers}).status_code == 500
        cookies = dict(learner.cookies)

    replacement = RecordingWorker()
    with TestClient(app_for(path, replacement), cookies=cookies) as learner:
        attempt = f"/attempts/{opened['attempt_id']}"
        pending = learner.get(attempt).json()
        assert pending["status"] == "grading" and pending["issue"] is None
        assert pending["next_action"] == "resume_assessment"
        assert post(learner, attempt+"/retry", "wait-for-lease") == pending
        assert not hasattr(replacement, "resumed_request")
        with OrchestratorDatabase(path).transaction(write=True) as db:
            db.execute("UPDATE curriculum_operations SET lease_until = 0 WHERE request_id = 'frozen'")
        assert learner.get(attempt).json()["next_action"] == "retry_assessment"
        final = post(learner, attempt+"/retry", "wait-for-lease")
        assert final["attempt_id"] == opened["attempt_id"] and final["course_complete"]
        assert replacement.resumed_request == interrupted.interrupted_request


def test_report_and_abandon_preserve_owned_assignment(tmp_path):
    path = tmp_path / "assessment.db"
    with TestClient(app_for(path, WorkbenchAssessment())) as a, TestClient(app_for(path, WorkbenchAssessment())) as b:
        sign_in(a, "a")
        sign_in(b, "b")
        state = route(a)
        session = f"/sessions/{state['session_id']}"
        exercise = post(a, session+"/turns", "teach", kind="start")["pending_exercise"]
        assert exercise is not None
        post(a, session+"/finish-study", "ready", assignment_revision=state["assignment_revision"])
        opened = post(a, session+"/assessments", "attempt")
        attempt = f"/attempts/{opened['attempt_id']}"
        report = {"item_id": items(opened)[0]["id"], "reason": "The scenario leaves the input type unclear."}
        for action, body in (("retry", {}), ("abandon", {}), ("issues", report)):
            assert b.post(f"{attempt}/{action}", json={"request_id": action, **body}).status_code == 404
        assert a.post(attempt+"/issues", json={"request_id": "bad-item", **(report | {"item_id": "other"})}).status_code == 404
        received = post(a, attempt+"/issues", "report", **report)
        assert received["status"] == "pending_review" and received["item_id"] == report["item_id"]
        assert post(a, attempt+"/issues", "report", **report) == received
        changed = report | {"reason": "A different report"}
        assert a.post(attempt+"/issues", json={"request_id": "report", **changed}).status_code == 409
        assert a.get(attempt).json() == opened
        closed = post(a, attempt+"/abandon", "abandon")
        assert closed["attempt"]["status"] == "abandoned" and closed["attempt"]["outcome"] is None
        assert closed["study"]["pending_exercise"] == exercise and closed["study"]["next_action"] == "answer_exercise"
        assert closed["study"]["active_attempt_id"] is None
        assert post(a, attempt+"/abandon", "abandon") == closed
        assert a.post(submit_url(opened), json={"request_id": "late", "answers": []}).status_code == 409
        assert not a.get("/curricula/1").json()["courses"][1]["available"]
        cookies = dict(a.cookies)

    with TestClient(app_for(path, WorkbenchAssessment()), cookies=cookies) as a:
        assert a.get(attempt).json() == closed["attempt"]
        assert post(a, attempt+"/issues", "report", **report) == received
        with OrchestratorDatabase(path).transaction() as db:
            records = db.execute("SELECT report_id, reason, status FROM assessment_issues").fetchall()
            assert [tuple(row) for row in records] == [(received["report_id"], report["reason"], "pending_review")]
        assert a.post(session+"/assessments", json={"request_id": "not-ready"}).status_code == 409
        post(a, session+"/finish-study", "ready-again", assignment_revision=state["assignment_revision"])
        replacement = post(a, session+"/assessments", "replacement")
        assert replacement["scope"] == opened["scope"] and replacement["attempt_id"] != opened["attempt_id"]
        assert items(replacement)[0]["prompt"] != items(opened)[0]["prompt"]


def test_abandon_preparation_discards_late_worker_result(tmp_path):
    entered, release = Event(), Event()

    class DelayedWorker(WorkbenchAssessment):
        def prepare_assessment(self, request):
            entered.set()
            assert release.wait(8)
            return super().prepare_assessment(request)

    with TestClient(app_for(tmp_path / "assessment.db", DelayedWorker())) as a, ThreadPoolExecutor(1) as pool:
        sign_in(a, "a")
        state = route(a)
        session = f"/sessions/{state['session_id']}"
        post(a, session+"/finish-study", "ready", assignment_revision=state["assignment_revision"])
        starting = pool.submit(post, a, session+"/assessments", "attempt")
        try:
            assert entered.wait(4)
            attempt_id = a.get(session).json()["active_attempt_id"]
            attempt = f"/attempts/{attempt_id}"
            assert post(a, attempt+"/retry", "duplicate")["status"] == "preparing"
            abandoned = post(a, attempt+"/abandon", "leave")["attempt"]
            assert abandoned["status"] == "abandoned" and abandoned["presentation"] is None
        finally:
            release.set()
        assert starting.result(timeout=4) == abandoned
        assert post(a, session+"/assessments", "attempt") == abandoned
