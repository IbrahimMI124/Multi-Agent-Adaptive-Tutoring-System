from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from app.agents.planner.schemas import FamiliarityQuestion, FamiliarityResult, Recommendations
from app.agents.planner.workbench import WorkbenchPlanner, echo
from app.agents.tutor.schemas import LearnerInput
from app.contracts.models import StudyRecommendation
from app.db.database import OrchestratorDatabase
from app.db.repositories import CurriculumIssue, CurriculumRepository
from app.db.study_repository import StudyRepository
from app.orchestrator.familiarity import FamiliarityReply
from app.orchestrator.orchestrator import Orchestrator
from app.orchestrator.study import CourseStudy
from app.orchestrator.workflows import BuildSelection, CurriculumWorkflow

from .component_fixtures import ARCHITECTURE, CONTRACTS, PROPOSAL

LEARNER = "learner"


class RecordingPlanner(WorkbenchPlanner):
    def __init__(self):
        self.calls = []

    def check_familiarity(self, request):
        self.calls.append(request)
        return super().check_familiarity(request)


def setup(tmp_path, planner):
    path = tmp_path / "study.db"
    repo = StudyRepository(CurriculumRepository(OrchestratorDatabase(path)))
    workflow = CurriculumWorkflow(repo.operations, planner)
    preview = workflow.preview_goal(LEARNER, "preview", PROPOSAL.goal)
    workflow.build_curriculum(LEARNER, "publish", BuildSelection(preview_id=preview.preview_id))
    return path, repo, CourseStudy(repo, planner), workflow


def opt_in(study):
    return study.open_course(LEARNER, "enter", 1, CONTRACTS.id, start_as_planned=False)


def respond(study, state, answer, request_id="answer"):
    return study.respond_to_familiarity(
        LEARNER, state.context.session_id, request_id,
        FamiliarityReply(question_id=state.familiarity_question.id, answer=answer),
    )


def test_partial_skip_persists_self_report_and_preserves_prerequisite(tmp_path, tutor):
    planner = RecordingPlanner()
    path, repo, study, workflow = setup(tmp_path, planner)
    initial = opt_in(study)
    session_id = initial.context.session_id
    assert planner.calls[0].payload.remaining_prompt_budget == 2
    assert not initial.context.evidence and initial.familiarity_question
    with pytest.raises(CurriculumIssue, match="pending familiarity"):
        Orchestrator(repo, tutor).teach_turn(LEARNER, session_id, "early", LearnerInput(kind="start"))

    reopened = StudyRepository(CurriculumRepository(OrchestratorDatabase(path)))
    study = CourseStudy(reopened, planner)
    assert study.resume_session(LEARNER, session_id) == initial
    assert study.open_course(LEARNER, "reopen", 1, CONTRACTS.id, start_as_planned=False) == initial
    assigned = respond(study, initial, "preconditions")
    assert respond(study, initial, "preconditions") == assigned
    assert len(planner.calls) == 2
    assert assigned.familiarity_question is None
    assert assigned.skipped_instruction_objective_ids == ("spec_parts",)
    assert assigned.assignment[0].objective_ids == ("abstraction",)
    assert assigned.objective.id == "abstraction" and assigned.assignment_revision == 2
    assert {entry.kind for entry in assigned.context.evidence} == {"self_report"}
    assert {entry.status for entry in assigned.context.evidence} == {"reported"}
    assert planner.calls[1].payload.evidence == assigned.context.evidence
    assert not workflow.get_curriculum(LEARNER, 1).courses[1].available
    with pytest.raises(CurriculumIssue, match="prerequisite"):
        study.open_course(LEARNER, "locked", 1, ARCHITECTURE.id)
    reply = Orchestrator(reopened, tutor).teach_turn(LEARNER, session_id, "teach", LearnerInput(kind="start"))
    assert reply.output.objective_id == "abstraction"
    assert "implementation" in reply.output.pending_exercise.prompt


def test_ambiguous_answer_offers_one_focused_followup_and_stale_answers_fail(tmp_path):
    planner = RecordingPlanner()
    _, _, study, _ = setup(tmp_path, planner)
    initial = opt_in(study)
    followup = respond(study, initial, "I am unsure", "first")
    assert followup.familiarity_question.objective_ids == ("spec_parts",)
    assert followup.familiarity_question_ids == ("known-objectives", "preconditions-followup")
    with pytest.raises(CurriculumIssue, match="Familiarity question is unavailable"):
        respond(study, initial, "both", "late")
    done = respond(study, followup, "yes", "second")
    assert done.familiarity_question is None
    assert done.skipped_instruction_objective_ids == ("spec_parts",)
    assert [call.payload.remaining_prompt_budget for call in planner.calls] == [2, 1, 0]


@pytest.mark.parametrize("after_followup", [False, True])
def test_continue_as_planned_at_either_question(tmp_path, after_followup):
    planner = RecordingPlanner()
    _, _, study, _ = setup(tmp_path, planner)
    pending = opt_in(study)
    if after_followup:
        pending = respond(study, pending, "maybe")
    expected_calls = len(planner.calls)
    reply = FamiliarityReply(continue_as_planned=True)
    done = study.respond_to_familiarity(LEARNER, pending.context.session_id, "skip", reply)
    assert len(planner.calls) == expected_calls
    assert done.familiarity_question is None and not done.skipped_instruction_objective_ids
    assert done.assignment_revision == 1
    assert done.assignment[0].objective_ids == ("spec_parts", "abstraction")
    assert done.context.evidence == pending.context.evidence


def test_untrusted_skip_and_a_third_question_fail_conservatively(tmp_path):
    class BadPlanner(RecordingPlanner):
        def check_familiarity(self, request):
            answer = request.payload.answer
            if answer is not None and answer.answer == "try third":
                return FamiliarityResult(**echo(request), output=FamiliarityQuestion(
                    id="third", objective_ids=("spec_parts",), prompt="Another question?",
                ))
            if answer is not None and answer.answer == "unsupported skip":
                return FamiliarityResult(**echo(request), output=Recommendations(recommendations=(
                    StudyRecommendation(course_id=CONTRACTS.id, objective_ids=("spec_parts",),
                                        action="skip_instruction", reason="Unlinked self-report.", evidence_refs=("missing",)),
                )))
            return super().check_familiarity(request)

    _, _, study, _ = setup(tmp_path, BadPlanner())
    initial = opt_in(study)
    followup = respond(study, initial, "uncertain", "one")
    done = respond(study, followup, "try third", "two")
    assert done.familiarity_question is None
    assert done.familiarity_note and not done.skipped_instruction_objective_ids
    assert done.assignment == initial.assignment

    other_dir = tmp_path / "other"
    other_dir.mkdir()
    _, _, other, _ = setup(other_dir, BadPlanner())
    initial = opt_in(other)
    assert respond(other, initial, "unsupported skip").assignment == initial.assignment


def test_continue_as_planned_wins_over_delayed_planner_answer(tmp_path):
    entered, release = Event(), Event()

    class SlowPlanner(RecordingPlanner):
        def check_familiarity(self, request):
            output = super().check_familiarity(request)
            if request.payload.answer is not None:
                entered.set()
                assert release.wait(timeout=5)
            return output

    _, _, study, _ = setup(tmp_path, SlowPlanner())
    initial = opt_in(study)
    with ThreadPoolExecutor(max_workers=1) as pool:
        in_flight = pool.submit(respond, study, initial, "both")
        try:
            assert entered.wait(timeout=5)
            continued = study.respond_to_familiarity(
                LEARNER, initial.context.session_id, "plain", FamiliarityReply(continue_as_planned=True),
            )
        finally:
            release.set()
        with pytest.raises(CurriculumIssue, match="session changed"):
            in_flight.result(timeout=5)
    assert continued == study.resume_session(LEARNER, initial.context.session_id)
    assert continued.assignment == initial.assignment and not continued.context.evidence
