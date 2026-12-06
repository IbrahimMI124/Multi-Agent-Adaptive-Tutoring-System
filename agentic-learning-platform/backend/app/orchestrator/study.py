"""Open or restore an owned course session using the planned study assignment."""

from uuid import uuid4

from ..agents.learning_context.schemas import ContextRecord
from ..agents.tutor.schemas import Strategy
from ..contracts.common import Issue
from ..contracts.models import PublishedCurriculum, StudyRecommendation
from ..db.repositories import CurriculumIssue
from ..db.study_repository import StudyRepository
from .orchestrator import TeachingSession
from .workflows import prerequisite_blockers

GUIDED_PRACTICE = Strategy(
    id="guided_practice", version=1,
    instructions="Ask the learner to try a task on the assigned objective, then respond with formative feedback.",
)


class CourseStudy:
    def __init__(self, repository: StudyRepository):
        self.repository = repository

    def open_course(
        self, learner_id: str, request_id: str, version: int, course_id: str,
    ) -> TeachingSession:
        if not learner_id.strip() or not request_id.strip() or not course_id.strip():
            raise CurriculumIssue(Issue(code="missing_input", reason="Learner, request, and course are required"))

        def initial_state(curriculum: PublishedCurriculum) -> TeachingSession:
            course = next((course for course in curriculum.proposal.courses if course.id == course_id), None)
            if course is None:
                raise CurriculumIssue(Issue(code="invalid_reference", reason="Course is unavailable"))
            blockers = prerequisite_blockers(curriculum)[course_id]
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
            )

        return self.repository.open(learner_id, request_id, version, course_id, initial_state)

    def resume_session(self, learner_id: str, session_id: str) -> TeachingSession:
        return self.repository.resume(learner_id, session_id)
