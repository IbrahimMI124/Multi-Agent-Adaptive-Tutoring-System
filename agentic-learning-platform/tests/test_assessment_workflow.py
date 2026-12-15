from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

from app.agents.assessment.workbench import WorkbenchAssessment
from app.agents.planner.schemas import Recommendations, ReviewResult
from app.agents.planner.workbench import WorkbenchPlanner
from app.agents.tutor.workbench import WorkbenchTutor
from app.api.learner_app import create_learner_app
from app.contracts.models import StudyRecommendation
from app.db.assessment_repository import AssessmentRepository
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


def test_old_open_assessment_without_required_reasoning_cannot_clear_course(tmp_path):
    database = OrchestratorDatabase(tmp_path / "legacy.db")
    app = create_learner_app(database, ACCOUNTS, WorkbenchPlanner(), WorkbenchTutor(), WorkbenchAssessment())
    with TestClient(app) as learner:
        sign_in(learner, "a")
        state = route(learner)
        session = f"/sessions/{state['session_id']}"
        post(learner, session+"/finish-study", "finish", assignment_revision=state["assignment_revision"])
        attempt = post(learner, session+"/assessments", "prepare")
        with database.transaction(write=True) as db:
            saved = AssessmentRepository.get_in(db, "a", attempt["attempt_id"])
            snapshot = saved.prepared.snapshot
            first, second = snapshot.items
            factual = first.criteria[0].model_copy(update={"reasoning_required": False})
            snapshot = snapshot.model_copy(update={
                "items": (first.model_copy(update={"criteria": (factual,)}), second),
            })
            prepared = saved.prepared.model_copy(update={"snapshot": snapshot})
            AssessmentRepository.save(db, "a", saved.model_copy(update={"prepared": prepared}))
        rejected = post(learner, submit_url(attempt), "submit", answers=[
            answer(items(attempt)[0], SPEC), answer(items(attempt)[1], ABSTRACTION),
        ])
        assert rejected["status"] == "failed" and rejected["issue"]["code"] == "snapshot_invalid"
        assert rejected["issue"]["affected_refs"] == ["spec_parts"]
        assert not learner.get("/curricula/active").json()["courses"][1]["available"]
        replacement = post(learner, session+"/assessments", "prepare-replacement")
        assert replacement["status"] == "open"


def test_advancing_objectives_resumes_without_skipping_or_grading(tmp_path):
    path = tmp_path / "study.db"
    with TestClient(app_for(path, WorkbenchAssessment())) as learner, TestClient(app_for(path, WorkbenchAssessment())) as other:
        sign_in(learner, "a")
        sign_in(other, "b")
        state = route(learner)
        session = f"/sessions/{state['session_id']}"
        advance = session + "/advance-objective"
        first = post(learner, session+"/turns", "begin", kind="start")["pending_exercise"]
        posted = post(
            learner, session+"/turns", "assisted", kind="exercise_answer",
            exercise_id=first["id"], text="The caller.",
        )
        probe = posted["pending_exercise"]
        assert probe["id"] != first["id"] and probe["prompt"] != first["prompt"]
        assert not probe["assistance_history"] and posted["next_action"] == "answer_exercise"

        before = {"objective_id": state["objective_id"], "assignment_revision": state["assignment_revision"]}
        assert other.post(advance, json={"request_id": "foreign", **before}).status_code == 404
        assert learner.post(advance, json={"request_id": "pending", **before}).status_code == 409
        assert learner.get(session).json()["pending_exercise"] == probe

        independent = post(
            learner, session+"/turns", "independent", kind="exercise_answer", exercise_id=probe["id"],
            text="The caller must supply a valid index. The function returns the value at that index.",
        )
        assert independent["next_action"] == "advance_objective"
        assert independent["advance_suggestion"]["objective_id"] == "spec_parts"
        saved = learner.get(session).json()
        assert saved["objective_id"] == "spec_parts" and saved["advance_suggestion"] == independent["advance_suggestion"]
        advanced = post(learner, advance, "first-advance", **before)
        assert advanced["objective_id"] == "abstraction" and advanced["assignment_revision"] == 2
        assert advanced["assignment_objective_ids"] == ["spec_parts", "abstraction"]
        assert advanced["next_action"] == "teach_turn" and not advanced["course_complete"]
        cookies = dict(learner.cookies)

    with TestClient(app_for(path, WorkbenchAssessment()), cookies=cookies) as learner:
        assert learner.get(session).json() == advanced
        second = post(learner, session+"/turns", "next-objective", kind="start")["pending_exercise"]
        assert second["objective_id"] == "abstraction"
        assert post(learner, advance, "first-advance", **before) == advanced
        assert learner.post(advance, json={"request_id": "stale", **before}).status_code == 409
        assert learner.post(
            advance, json={"request_id": "stale-exercise", "objective_id": "abstraction",
                           "assignment_revision": 2, "set_aside_exercise_id": first["id"]},
        ).status_code == 409
        assert learner.get(session).json()["pending_exercise"] == second
        finished = post(
            learner, advance, "last", objective_id="abstraction", assignment_revision=2,
            set_aside_exercise_id=second["id"],
        )
        assert finished["objective_id"] is None and finished["next_action"] == "finish_study"
        assert learner.post(session+"/assessments", json={"request_id": "too-soon"}).status_code == 409
        confirmed = post(learner, session+"/finish-study", "confirm", assignment_revision=finished["assignment_revision"])
        assert confirmed["next_action"] == "start_completion_assessment"
        assert not learner.get("/curricula/1").json()["courses"][1]["available"]
        formal = post(learner, session+"/assessments", "formal")
        assert formal["scope"]["objective_ids"] == ["spec_parts", "abstraction"]


def test_finishing_a_focused_review_advances_to_verification(tmp_path):
    with TestClient(app_for(tmp_path / "review.db", WorkbenchAssessment())) as learner:
        sign_in(learner, "a")
        initial = route(learner)
        session = f"/sessions/{initial['session_id']}"
        post(learner, session+"/finish-study", "confirm", assignment_revision=initial["assignment_revision"])
        full = post(learner, session+"/assessments", "full")
        report = post(learner, submit_url(full), "first-grade", answers=[
            answer(items(full)[0], SPEC), answer(items(full)[1], ""),
        ])
        review = learner.get(session).json()
        assert review["assignment_objective_ids"] == report["review_objective_ids"] == ["abstraction"]
        practice = post(learner, session+"/turns", "review", kind="start")["pending_exercise"]
        result = post(
            learner, session+"/advance-objective", "confirm-review", objective_id=review["objective_id"],
            assignment_revision=review["assignment_revision"], set_aside_exercise_id=practice["id"],
        )
        assert result["objective_id"] is None and result["next_action"] == "finish_study"
        assert not result["course_complete"] and result["assignment_objective_ids"] == ["abstraction"]
        ready = post(learner, session+"/finish-study", "done-reviewing", assignment_revision=result["assignment_revision"])
        assert ready["next_action"] == "start_verification"
        verify = post(learner, session+"/assessments", "verify", purpose="post_remediation_verification")
        assert verify["scope"]["objective_ids"] == ["abstraction"]


@pytest.mark.parametrize("failure", ["timeout", "wrong_evidence"])
def test_invalid_planner_review_falls_back_without_losing_the_grade(tmp_path, failure):
    class FaultyPlanner(WorkbenchPlanner):
        def recommend_review(self, request):
            if failure == "timeout":
                raise TimeoutError
            spec_evidence = next(e for e in request.payload.evidence if e.objective_id == "spec_parts")
            return ReviewResult(
                request_id=request.request_id, action=request.action, references=request.references,
                output=Recommendations(recommendations=(StudyRecommendation(
                    course_id=request.payload.course_id, objective_ids=("abstraction",), action="review",
                    reason="An unsupported recommendation.", evidence_refs=(spec_evidence.id,),
                ),)),
            )

    app = create_learner_app(
        OrchestratorDatabase(tmp_path / "fallback.db"), ACCOUNTS, FaultyPlanner(),
        WorkbenchTutor(), WorkbenchAssessment(),
    )
    with TestClient(app) as learner:
        sign_in(learner, "a")
        state = route(learner)
        session = f"/sessions/{state['session_id']}"
        post(learner, session+"/finish-study", "confirm", assignment_revision=state["assignment_revision"])
        attempt = post(learner, session+"/assessments", "prepare")
        report = post(learner, submit_url(attempt), "grade", answers=[
            answer(items(attempt)[0], SPEC), answer(items(attempt)[1], ""),
        ])
        assert report["status"] == "graded" and report["review_objective_ids"] == ["abstraction"]
        assert learner.get(session).json()["review_guidance"] == [{
            "objective_ids": ["abstraction"], "reason": "Review the objectives still outstanding.",
        }]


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


@pytest.mark.parametrize("initial_status", ["open", "preparing"])
def test_replan_supersedes_unsubmitted_attempts_and_keeps_owned_history(tmp_path, initial_status):
    class FixtureWorker(WorkbenchAssessment):
        def prepare_assessment(self, request):
            if initial_status == "preparing":
                raise TimeoutError
            return super().prepare_assessment(request)

    path = tmp_path / "replan.db"
    with TestClient(app_for(path, FixtureWorker())) as learner, TestClient(app_for(path, FixtureWorker())) as other:
        sign_in(learner, "a")
        sign_in(other, "b")
        assert learner.get("/curricula/active").status_code == 404
        original = route(learner)
        session = f"/sessions/{original['session_id']}"
        post(learner, session+"/finish-study", "ready", assignment_revision=original["assignment_revision"])
        attempt = post(learner, session+"/assessments", "attempt")
        assert attempt["status"] == initial_status
        new_goal = post(learner, "/goal-previews", "updated-goal", goal="Design reliable software interfaces")
        replacement = post(
            learner, "/curricula/1/replan", "replace", reason="Change the goal", updated_preview_id=new_goal["preview_id"],
        )
        assert replacement["active"] and replacement["curriculum"]["version"] == 2
        assert replacement["curriculum"]["proposal"]["goal"] == "Design reliable software interfaces"
        assert learner.get("/curricula/active").json() == replacement
        inactive = learner.get("/curricula/1").json()
        assert not inactive["active"] and inactive["courses"][0]["session_id"] == original["session_id"]
        history = learner.get(session).json()
        assert not history["curriculum_active"] and history["assessment_attempt_ids"] == [attempt["attempt_id"]]
        assert history["active_attempt_id"] is None and history["next_action"] == "get_active_curriculum"
        attempt_path = f"/attempts/{attempt['attempt_id']}"
        archived = learner.get(attempt_path).json()
        assert archived["status"] == "abandoned" and archived["issue"]["code"] == "superseded"
        assert archived["presentation"] == attempt["presentation"]
        assert archived["next_action"] == "get_active_curriculum" and archived["curriculum_version"] == 1
        assert post(learner, attempt_path+"/retry", "old-retry") == archived
        assert post(learner, session+"/assessments", "attempt") == archived
        assert learner.post(submit_url(attempt), json={"request_id": "submit-old", "answers": []}).status_code == 409
        assert other.get(session).status_code == other.get(attempt_path).status_code == 404
        assert other.get("/curricula/2").status_code == 404
        assert learner.post(ENTRY, json={"request_id": "reopen", "start_as_planned": True}).status_code == 409
        newer_session = post(
            learner, "/curricula/2/courses/interface_contracts/sessions", "start-new", start_as_planned=True,
        )
        assert newer_session["session_id"] != original["session_id"] and not newer_session["recent_turns"]


@pytest.mark.parametrize("recover", [False, True])
def test_grading_after_replan_changes_only_the_original_version(tmp_path, recover):
    entered, release = Event(), Event()

    class DelayedWorker(WorkbenchAssessment):
        def grade_submission(self, request):
            if not entered.is_set():
                entered.set()
                if recover:
                    raise TimeoutError
                assert release.wait(8)
            return super().grade_submission(request)

    with TestClient(app_for(tmp_path / "late.db", DelayedWorker())) as learner, ThreadPoolExecutor(1) as pool:
        sign_in(learner, "a")
        original = route(learner)
        session = f"/sessions/{original['session_id']}"
        post(learner, session+"/finish-study", "ready", assignment_revision=original["assignment_revision"])
        attempt = post(learner, session+"/assessments", "attempt")
        answers = [answer(items(attempt)[0], SPEC), answer(items(attempt)[1], ABSTRACTION)]
        submission = pool.submit(post, learner, submit_url(attempt), "submit", answers=answers)
        try:
            assert entered.wait(4)
            if recover:
                assert submission.result(timeout=4)["status"] == "grading"
            replacement = post(learner, "/curricula/1/replan", "replace", reason="Use a different plan")
            assert replacement["active"] and not replacement["courses"][1]["available"]
            pending = learner.get(session).json()
            assert not pending["curriculum_active"] and pending["active_attempt_id"] == attempt["attempt_id"]
            if recover:
                graded = post(learner, f"/attempts/{attempt['attempt_id']}/retry", "recover-old")
        finally:
            release.set()
        if not recover:
            graded = submission.result(timeout=4)
        assert graded["course_complete"] and graded["curriculum_version"] == 1 and not graded["curriculum_active"]
        assert learner.get("/curricula/1").json()["courses"][1]["available"]
        assert learner.get("/curricula/active").json() == replacement
        assert not learner.get("/curricula/2").json()["courses"][0]["complete"]


def test_preparation_includes_shown_prompts_but_not_learner_answers(tmp_path):
    class RecordingAssessment(WorkbenchAssessment):
        def __init__(self):
            self.requests = []
        def prepare_assessment(self, request):
            self.requests.append(request)
            return super().prepare_assessment(request)
    engine = RecordingAssessment()
    with TestClient(app_for(tmp_path / 'freshness-history.db', engine)) as learner:
        sign_in(learner, 'a')
        state = route(learner)
        session = f"/sessions/{state['session_id']}"
        first = post(learner, session+'/assessments', 'first', purpose='targeted_check', objective_ids=['spec_parts'])
        answer_text = 'Private learner answer text.'
        post(learner, submit_url(first), 'answer-first', answers=[answer(items(first)[0], answer_text)])
        second = post(learner, session+'/assessments', 'second', purpose='targeted_check', objective_ids=['spec_parts'])
        exclusions = engine.requests[-1].payload.exclusions
        assert items(first)[0]['prompt'] in exclusions.prior_prompts
        assert answer_text not in exclusions.model_dump_json()
        assert items(second)[0]['prompt'] != items(first)[0]['prompt']


def test_freshness_history_is_scoped_to_assessed_objectives(tmp_path):
    class RecordingAssessment(WorkbenchAssessment):
        def __init__(self): self.requests = []
        def prepare_assessment(self, request):
            self.requests.append(request)
            return super().prepare_assessment(request)
    engine = RecordingAssessment()
    with TestClient(app_for(tmp_path / 'freshness-scope.db', engine)) as learner:
        sign_in(learner, 'a')
        state = route(learner)
        session = f"/sessions/{state['session_id']}"
        first = post(learner, session+'/assessments', 'first', purpose='targeted_check', objective_ids=['spec_parts'])
        post(learner, submit_url(first), 'answer-first', answers=[answer(items(first)[0], '')])
        post(learner, session+'/assessments', 'second', purpose='targeted_check', objective_ids=['abstraction'])
        assert items(first)[0]['prompt'] not in engine.requests[-1].payload.exclusions.prior_prompts
