"""Goal preview, first curriculum publication, and the learner's saved roadmap."""

from collections.abc import Callable
from typing import TypeVar
from uuid import uuid4

from pydantic import Field

from ..agents.planner.agent import Planner
from ..agents.planner.schemas import (
    BuildInput, BuildRequest, BuildResult, Clarification, GoalInput, GoalPreview, PreviewRequest, PreviewResult,
)
from ..contracts.common import Contract, Issue, References, WorkerRequest, WorkerResult
from ..contracts.models import Course, PublishedCurriculum, SourceReference
from ..db.repositories import CurriculumIssue, CurriculumRepository, Operation

Result = TypeVar("Result", PreviewResult, BuildResult)


class BuildSelection(Contract):
    preview_id: str = Field(min_length=1)
    selected_direction: str | None = None
    approved_sources: tuple[SourceReference, ...] = ()


class Preview(Contract):
    preview_id: str
    preview: GoalPreview
    next_action: str = "build_curriculum"


class CourseAvailability(Contract):
    course: Course
    available: bool
    blocked_by: tuple[str, ...]
    complete: bool = False


class Roadmap(Contract):
    curriculum: PublishedCurriculum
    courses: tuple[CourseAvailability, ...]
    next_action: str = "open_course"


def prerequisite_blockers(
    curriculum: PublishedCurriculum, completed: frozenset[str] = frozenset(),
) -> dict[str, tuple[str, ...]]:
    """List outstanding direct predecessors from this learner's versioned clearance."""
    predecessors: dict[str, dict[str, None]] = {course.id: {} for course in curriculum.proposal.courses}
    for edge in curriculum.proposal.prerequisites:
        if edge.upstream_course_id not in completed:
            predecessors[edge.downstream_course_id][edge.upstream_course_id] = None
    return {course_id: tuple(blocked_by) for course_id, blocked_by in predecessors.items()}


class CurriculumWorkflow:
    """Caller provides the learner identity resolved by its authentication layer."""

    def __init__(self, repository: CurriculumRepository, planner: Planner):
        self.repository = repository
        self.planner = planner

    def preview_goal(
        self, learner_id: str, request_id: str, goal: str, clarifications: tuple[str, ...] = (),
    ) -> Preview | Clarification:
        self._validate_identity(learner_id, request_id)
        if not goal.strip():
            raise CurriculumIssue(Issue(code="missing_input", reason="Provide a learning goal"))
        inputs = GoalInput(goal=goal, clarifications=clarifications)
        claim = self.repository.reserve(
            learner_id, request_id, "preview_goal", inputs.model_dump_json(),
            lambda _: PreviewRequest(
                request_id=request_id, action="preview_goal",
                references=References(preview_id=str(uuid4())), payload=inputs,
            ).model_dump_json(),
        )
        request = PreviewRequest.model_validate_json(claim.worker_request_json)
        result = self._run(claim, request, PreviewResult, lambda: self.planner.preview_goal(request), goal)
        if isinstance(result.output, Clarification):
            return result.output
        assert isinstance(result.output, GoalPreview) and result.references.preview_id is not None
        return Preview(preview_id=result.references.preview_id, preview=result.output)

    def build_curriculum(
        self, learner_id: str, request_id: str, selection: BuildSelection,
    ) -> Roadmap:
        self._validate_identity(learner_id, request_id)

        def new_request(db):
            preview = self.repository.preview_for_build(db, learner_id, selection.preview_id)
            direction = selection.selected_direction
            if direction is None:
                direction = preview.interpreted_direction
            if direction not in (preview.interpreted_direction, *preview.alternatives):
                raise CurriculumIssue(Issue(code="invalid_reference", reason="Choose a direction from the saved preview"))
            return BuildRequest(
                request_id=request_id, action="build_curriculum",
                references=References(preview_id=selection.preview_id),
                payload=BuildInput(preview=preview, selected_direction=direction,
                                   approved_sources=selection.approved_sources),
            ).model_dump_json()

        claim = self.repository.reserve(
            learner_id, request_id, "build_curriculum", selection.model_dump_json(), new_request,
        )
        request = BuildRequest.model_validate_json(claim.worker_request_json)
        self._run(claim, request, BuildResult, lambda: self.planner.build_curriculum(request),
                  request.payload.preview.goal, request.payload.selected_direction)
        return self.get_curriculum(learner_id, version=1)

    def get_curriculum(self, learner_id: str, version: int) -> Roadmap:
        curriculum = self.repository.get(learner_id, version)
        completed = self.repository.completions(learner_id, version)
        predecessors = prerequisite_blockers(curriculum, completed)
        return Roadmap(curriculum=curriculum, courses=tuple(
            CourseAvailability(course=course, available=not predecessors[course.id],
                               blocked_by=predecessors[course.id], complete=course.id in completed)
            for course in curriculum.proposal.courses
        ))

    @staticmethod
    def _validate_identity(learner_id: str, request_id: str) -> None:
        if not learner_id.strip() or not request_id.strip():
            raise CurriculumIssue(Issue(code="missing_input", reason="Learner and request references are required"))

    def _run(
        self, claim: Operation, request: WorkerRequest, result_type: type[Result],
        invoke: Callable[[], WorkerResult], expected_goal: str, expected_direction: str | None = None,
    ) -> Result:
        if claim.result_json is not None:
            accepted = result_type.model_validate_json(claim.result_json)
        else:
            issue = None
            try:
                raw = invoke()
                if not isinstance(raw, WorkerResult):
                    raise ValueError("Planner did not return a worker result")
                report = result_type.model_validate_json(raw.model_dump_json())
                if not report.matches(request):
                    raise ValueError("Planner result references do not match the request")
                payload = report.output
                if payload is not None and not isinstance(payload, Clarification):
                    if payload.goal != expected_goal or (
                        expected_direction is not None and payload.direction != expected_direction
                    ):
                        raise ValueError("Planner changed the accepted goal or direction")
            except TimeoutError:
                issue = Issue(code="unavailable", reason="Planner timed out", retryable=True)
            except ValueError:
                issue = Issue(code="invalid_output", reason="Planner returned an invalid result")
            if issue is not None:
                report = result_type(
                    request_id=request.request_id, action=request.action, references=request.references, issue=issue,
                )
            accepted = result_type.model_validate_json(self.repository.finish(claim, report))
        if accepted.issue is not None:
            raise CurriculumIssue(accepted.issue)
        return accepted
