from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest

from app.agents.tutor.schemas import LearnerInput
from app.db.database import OrchestratorDatabase
from app.db.repositories import CurriculumIssue, CurriculumRepository
from app.db.study_repository import StudyRepository
from app.orchestrator.orchestrator import Orchestrator
from app.orchestrator.study import CourseStudy
from app.orchestrator.workflows import BuildSelection, CurriculumWorkflow

from .component_fixtures import ARCHITECTURE, CONTRACTS, PROPOSAL
from .fakes.tutor import FixtureTutor

LEARNER = "learner"
OTHER = "other"


@pytest.fixture
def published(tmp_path, planner):
    path = tmp_path / "study.sqlite3"
    operations = CurriculumRepository(OrchestratorDatabase(path))
    curriculum = CurriculumWorkflow(operations, planner)
    preview = curriculum.preview_goal(LEARNER, "preview", PROPOSAL.goal)
    roadmap = curriculum.build_curriculum(LEARNER, "publish", BuildSelection(preview_id=preview.preview_id))
    return path, StudyRepository(operations), roadmap.curriculum.version


def test_reopen_continues_the_same_course_and_restores_the_tutor_exercise(published, tutor):
    path, repository, version = published
    study = CourseStudy(repository)
    with pytest.raises(CurriculumIssue, match="prerequisite") as locked:
        study.open_course(LEARNER, "entry-locked", version, ARCHITECTURE.id)
    assert locked.value.issue.affected_refs == (CONTRACTS.id,)
    with pytest.raises(CurriculumIssue, match="Curriculum is unavailable"):
        study.open_course(OTHER, "entry", version, CONTRACTS.id)

    initial = study.open_course(LEARNER, "entry", version, CONTRACTS.id)
    session_id = initial.context.session_id
    assert initial.assignment[0].objective_ids == ("spec_parts", "abstraction")
    assert initial.objective.id == "spec_parts"
    assert initial.strategy.id == "guided_practice"

    start = LearnerInput(kind="start")
    first = Orchestrator(repository, tutor).teach_turn(LEARNER, session_id, "first", start)
    exercise = first.output.pending_exercise
    assert exercise is not None

    reopened = StudyRepository(CurriculumRepository(OrchestratorDatabase(path)))
    study = CourseStudy(reopened)
    current = study.resume_session(LEARNER, session_id)
    assert current == study.open_course(LEARNER, "reentry", version, CONTRACTS.id)
    assert study.open_course(LEARNER, "entry", version, CONTRACTS.id) == initial
    assert (current.assignment, current.assignment_revision, current.strategy) == (
        initial.assignment, initial.assignment_revision, initial.strategy,
    )
    assert current.pending_exercise == exercise
    assert current.context.transcript[0].reply == first.output.reply

    worker = FixtureTutor()
    service = Orchestrator(reopened, worker)
    assert service.teach_turn(LEARNER, session_id, "first", start) == first
    assert worker.requests == []
    with pytest.raises(CurriculumIssue, match="pending exercise"):
        service.teach_turn(LEARNER, session_id, "stale-answer",
                           LearnerInput(kind="exercise_answer", text="The caller.", exercise_id="wrong-exercise"))
    with pytest.raises(CurriculumIssue, match="Study session is unavailable"):
        service.teach_turn(OTHER, session_id, "private-result", start)
    with pytest.raises(CurriculumIssue, match="Study session is unavailable"):
        study.resume_session(OTHER, session_id)
    with pytest.raises(CurriculumIssue, match="different input"):
        service.teach_turn(LEARNER, session_id, "entry", start)

    reply = service.teach_turn(
        LEARNER, session_id, "answer",
        LearnerInput(kind="exercise_answer", exercise_id=exercise.id, text="The caller."),
    )
    assert reply.output.observations[0].assistance == "hinted"
    assert study.resume_session(LEARNER, session_id).context.evidence[0].origin_id == reply.references.turn_id


def test_concurrent_opens_converge_on_one_session(published):
    _, repository, version = published
    study = CourseStudy(repository)
    ready = Barrier(2)

    def enter(request_id):
        ready.wait(timeout=5)
        return study.open_course(LEARNER, request_id, version, CONTRACTS.id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(enter, ("entry-a", "entry-b"))
    assert first == second
    with repository.operations.database.transaction() as db:
        assert db.execute("SELECT COUNT(*) FROM study_sessions").fetchone()[0] == 1


def test_late_tutor_result_does_not_replace_the_accepted_exercise(published, tutor):
    _, repository, version = published
    study = CourseStudy(repository)
    state = study.open_course(LEARNER, "entry", version, CONTRACTS.id)
    session_id = state.context.session_id
    started, release = Event(), Event()

    class SlowTutor(FixtureTutor):
        def teach_turn(self, request):
            result = super().teach_turn(request)
            started.set()
            assert release.wait(timeout=5)
            return result

    slow_worker = SlowTutor()
    slow = Orchestrator(repository, slow_worker)
    fast = Orchestrator(repository, tutor)
    start = LearnerInput(kind="start")
    switch = LearnerInput(kind="message", text="Use a worked example.", different_approach=True)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(slow.teach_turn, LEARNER, session_id, "slow", switch)
        try:
            assert started.wait(timeout=5)
            winning = fast.teach_turn(LEARNER, session_id, "fast", start)
        finally:
            release.set()
        rejected = pending.result(timeout=5)
    assert rejected.issue.code == "conflict" and not rejected.issue.retryable
    assert slow.teach_turn(LEARNER, session_id, "slow", switch) == rejected
    assert len(slow_worker.requests) == 1
    current = study.resume_session(LEARNER, session_id)
    assert current.pending_exercise == winning.output.pending_exercise
    assert len(current.context.transcript) == 1
    assert current.strategy == state.strategy and not current.strategy_changes


def test_requested_strategy_survives_restart_and_applies_to_next_turn(published, tutor):
    path, repository, version = published
    initial = CourseStudy(repository).open_course(LEARNER, "entry", version, CONTRACTS.id)
    session_id = initial.context.session_id
    service = Orchestrator(repository, tutor)
    first = service.teach_turn(LEARNER, session_id, "start", LearnerInput(kind="start"))
    switch = LearnerInput(kind="message", text="Use a worked example.", different_approach=True)
    advice = service.teach_turn(LEARNER, session_id, "change", switch)
    assert tutor.requests[-1].payload.strategy == initial.strategy
    assert advice.output.pending_exercise == first.output.pending_exercise
    assert service.teach_turn(LEARNER, session_id, "change", switch) == advice

    reopened = StudyRepository(CurriculumRepository(OrchestratorDatabase(path)))
    resumed = CourseStudy(reopened).resume_session(LEARNER, session_id)
    change, = resumed.strategy_changes
    assert change.signal == "learner_request" and change.turn_id == advice.references.turn_id
    assert resumed.strategy.id == "worked_example" and resumed.strategy == change.selected
    assert resumed.strategy.version == 1 and "analogous" in resumed.strategy.instructions
    assert resumed.assignment_revision == initial.assignment_revision
    assert not resumed.ready_for_assessment and not resumed.course_complete

    worker = FixtureTutor()
    service = Orchestrator(reopened, worker)
    worked = service.teach_turn(
        LEARNER, session_id, "apply", LearnerInput(kind="message", text="Show me the explanation."),
    )
    assert worker.requests[-1].payload.strategy == resumed.strategy
    assert "Worked example:" in worked.output.reply
    exercise = worked.output.pending_exercise
    assert exercise.id == first.output.pending_exercise.id
    answer = service.teach_turn(LEARNER, session_id, "answer", LearnerInput(
        kind="exercise_answer", text="The condition is the caller's responsibility.", exercise_id=exercise.id,
    ))
    assert answer.output.observations[0].assistance == "worked_example"

    service.teach_turn(LEARNER, session_id, "questioning", LearnerInput(
        kind="message", text="Ask me guided questions.", different_approach=True,
    ))
    questioning = service.teach_turn(LEARNER, session_id, "apply-questions", LearnerInput(
        kind="message", text="Let's go on.",
    ))
    assert worker.requests[-1].payload.strategy.id == "guided_questioning"
    assert questioning.output.reply == "What has to be true before the function can run?"


def test_summary_is_present_in_next_request_and_survives_restart(published, tutor):
    path, repository, version = published
    initial = CourseStudy(repository).open_course(LEARNER, "entry", version, CONTRACTS.id)
    session_id = initial.context.session_id
    service = Orchestrator(repository, tutor)
    for number in range(12):
        discussed = service.teach_turn(LEARNER, session_id, f"turn-{number}", LearnerInput(
            kind="message", text=f"Follow-up {number}.",
        ))
    assert tutor.requests[-1].payload.context.summary is None
    reopened = StudyRepository(CurriculumRepository(OrchestratorDatabase(path)))
    after = CourseStudy(reopened).resume_session(LEARNER, session_id).context
    summary, = after.objective_summaries
    assert summary.revision == 1 and summary.through_turn_id == discussed.references.turn_id
    assert len(after.transcript) == 12
    next_worker = FixtureTutor()
    Orchestrator(reopened, next_worker).teach_turn(LEARNER, session_id, "later", LearnerInput(
        kind="message", text="Continue.",
    ))
    sent = next_worker.requests[-1].payload.context
    assert sent.summary == summary and not sent.recent_turns


def test_tutor_timeout_releases_operation_and_reuses_frozen_turn(published):
    path, repository, version = published
    session = CourseStudy(repository).open_course(LEARNER, "entry", version, CONTRACTS.id)
    session_id = session.context.session_id

    class TimeoutTutor(FixtureTutor):
        def teach_turn(self, request):
            self.requests.append(request)
            raise TimeoutError

    worker = TimeoutTutor()
    start = LearnerInput(kind="start")
    failed = Orchestrator(repository, worker).teach_turn(LEARNER, session_id, "retry", start)
    assert failed.issue.retryable
    reopened = StudyRepository(CurriculumRepository(OrchestratorDatabase(path)))
    assert CourseStudy(reopened).resume_session(LEARNER, session_id) == session

    healthy = FixtureTutor()
    accepted = Orchestrator(reopened, healthy).teach_turn(LEARNER, session_id, "retry", start)
    assert accepted.output is not None
    assert healthy.requests == worker.requests
