"""Open or restore an owned study session and coordinate optional familiarity."""

from uuid import uuid4

from ..agents.learning_context.schemas import ContextRecord
from ..agents.planner.agent import Planner
from ..agents.planner.schemas import FamiliarityAnswer
from ..agents.tutor.schemas import Strategy
from ..contracts.common import Issue
from ..contracts.models import PublishedCurriculum, StudyRecommendation
from ..db.repositories import CurriculumIssue
from ..db.study_repository import StudyRepository, StudyUpdate
from .familiarity import FALLBACK, FamiliarityReply, as_planned, record_answer, run_familiarity
from .orchestrator import TeachingSession
from .workflows import prerequisite_blockers

GUIDED_PRACTICE = Strategy(
    id="guided_practice", version=1,
    instructions="Ask the learner to try a task on the assigned objective, then respond with formative feedback.",
)


class CourseStudy:
    def __init__(self, repository: StudyRepository, planner: Planner | None = None):
        self.repository = repository
        self.planner = planner

    def open_course(
        self, learner_id: str, request_id: str, version: int, course_id: str,
        *, start_as_planned: bool = True,
    ) -> TeachingSession:
        if not learner_id.strip() or not request_id.strip() or not course_id.strip():
            raise CurriculumIssue(Issue(code="missing_input", reason="Learner, request, and course are required"))

        def initial_state(curriculum: PublishedCurriculum, completed: frozenset[str]) -> TeachingSession:
            course = next((course for course in curriculum.proposal.courses if course.id == course_id), None)
            if course is None:
                raise CurriculumIssue(Issue(code="invalid_reference", reason="Course is unavailable"))
            blockers = prerequisite_blockers(curriculum, completed)[course_id]
            if blockers:
                raise CurriculumIssue(Issue(
                    code="conflict", reason="Complete the prerequisite courses before opening this course",
                    affected_refs=blockers,
                ))
            mandatory = tuple(objective for objective in course.objectives if objective.priority == "mandatory")
            assignment = StudyRecommendation(
                course_id=course_id, objective_ids=tuple(objective.id for objective in mandatory),
                action="study", reason="Start as planned with the required objectives in syllabus order.",
            )
            return TeachingSession(
                context=ContextRecord(
                    session_id=str(uuid4()), curriculum_version=curriculum.version, course_id=course_id,
                ),
                objective=mandatory[0], assignment=(assignment,), assignment_revision=1, strategy=GUIDED_PRACTICE,
                course_complete=course_id in completed,
            )

        if start_as_planned:
            return self.repository.open(learner_id, request_id, version, course_id, initial_state)

        def first_question(state: TeachingSession) -> TeachingSession:
            return self._check_familiarity(learner_id, request_id, state)

        return self.repository.open(learner_id, request_id, version, course_id, initial_state, first_question)

    def respond_to_familiarity(
        self, learner_id: str, session_id: str, request_id: str, reply: FamiliarityReply,
    ) -> TeachingSession:
        if not learner_id.strip() or not session_id.strip() or not request_id.strip():
            raise CurriculumIssue(Issue(code="missing_input", reason="Learner, session, and request are required"))
        claim = self.repository.reserve_familiarity(learner_id, session_id, request_id, reply.model_dump())
        if claim.result_json is not None:
            return self.repository.read_study_update(claim.result_json)
        expected = TeachingSession.model_validate_json(claim.worker_request_json)
        question = expected.familiarity_question
        if question is None:
            outcome = StudyUpdate(issue=Issue(code="conflict", reason="No familiarity question is pending"))
        elif reply.continue_as_planned:
            outcome = StudyUpdate(session=as_planned(expected))
        elif reply.question_id != question.id:
            outcome = StudyUpdate(issue=Issue(code="invalid_reference", reason="Familiarity question is unavailable"))
        else:
            assert reply.answer is not None
            answer = FamiliarityAnswer(question_id=question.id, answer=reply.answer)
            updated = self._check_familiarity(
                learner_id, request_id, record_answer(expected, question, reply.answer), answer,
            )
            outcome = StudyUpdate(session=updated)
        return self.repository.finish_familiarity(claim, expected, outcome)

    def _check_familiarity(
        self, learner_id: str, request_id: str, state: TeachingSession, answer: FamiliarityAnswer | None = None,
    ) -> TeachingSession:
        if self.planner is None:
            return as_planned(state, FALLBACK)
        curriculum = self.repository.operations.get(learner_id, state.context.curriculum_version)
        return run_familiarity(self.planner, request_id, state, curriculum, answer)

    def resume_session(self, learner_id: str, session_id: str) -> TeachingSession:
        return self.repository.resume(learner_id, session_id)
