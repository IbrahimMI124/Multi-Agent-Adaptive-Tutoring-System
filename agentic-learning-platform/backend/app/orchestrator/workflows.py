"""Goal preview, curriculum publication and replanning, and owned roadmaps."""

from collections.abc import Callable
from typing import TypeVar
from uuid import uuid4

from pydantic import Field

from ..agents.planner.agent import Planner
from ..agents.planner.schemas import (
    BuildInput, BuildRequest, BuildResult, Clarification, GoalInput, GoalPreview, PreviewRequest, PreviewResult,
    ReplanInput, ReplanProposal, ReplanRequest, ReplanResult,
)
from ..contracts.common import Contract, Issue, References, WorkerRequest, WorkerResult
from ..contracts.models import Course, CurriculumProposal, PublishedCurriculum, SourceReference
from ..db.assessment_repository import AssessmentRepository
from ..db.repositories import CurriculumIssue, CurriculumRepository, CurriculumRevision, Operation

Result = TypeVar("Result", PreviewResult, BuildResult, ReplanResult)


class BuildSelection(Contract):
    preview_id: str = Field(min_length=1)
    selected_direction: str | None = None
    approved_sources: tuple[SourceReference, ...] = ()


class ReplanSelection(Contract):
    reason: str = Field(min_length=1, max_length=4000, pattern=r"\S")
    updated_preview_id: str | None = Field(default=None, min_length=1, pattern=r"\S")


class Preview(Contract):
    preview_id: str
    preview: GoalPreview
    next_action: str = "build_curriculum"


class CourseAvailability(Contract):
    course: Course
    available: bool
    blocked_by: tuple[str, ...]
    complete: bool = False
    session_id: str | None = None


class Roadmap(Contract):
    curriculum: PublishedCurriculum
    courses: tuple[CourseAvailability, ...]
    next_action: str = "open_course"
    active: bool = True
    revision: CurriculumRevision | None = None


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
        self.assessments = AssessmentRepository(repository)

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

    def replan_curriculum(
        self, learner_id: str, request_id: str, version: int, selection: ReplanSelection,
    ) -> Roadmap:
        self._validate_identity(learner_id, request_id)

        def freeze(db):
            current, original_preview_id = self.repository.replan_base(db, learner_id, version)
            updated = None
            if selection.updated_preview_id is not None:
                updated = self.repository.owned_preview(db, learner_id, selection.updated_preview_id)
            return ReplanRequest(
                request_id=request_id, action="replan_curriculum",
                references=References(curriculum_version=version, preview_id=selection.updated_preview_id or original_preview_id),
                payload=ReplanInput(curriculum=current, reason=selection.reason, updated_preview=updated),
            ).model_dump_json()

        fingerprint = f"{version}:{selection.model_dump_json()}"
        claim = self.repository.reserve(learner_id, request_id, "replan_curriculum", fingerprint, freeze)
        request = ReplanRequest.model_validate_json(claim.worker_request_json)
        preview = request.payload.updated_preview
        current = request.payload.curriculum
        self._run(
            claim, request, ReplanResult, lambda: self.planner.replan_curriculum(request),
            preview.goal if preview else current.proposal.goal,
            preview.interpreted_direction if preview else current.proposal.direction,
            finish=lambda operation, result: self.repository.finish_replan(
                operation, request, result, self.assessments.supersede_unsubmitted,
            ),
        )
        return self.get_curriculum(learner_id, current.version + 1)

    def get_curriculum(self, learner_id: str, version: int | None = None) -> Roadmap:
        record = self.repository.read_roadmap(learner_id, version)
        predecessors = prerequisite_blockers(record.curriculum, record.completed)
        return Roadmap(curriculum=record.curriculum, courses=tuple(
            CourseAvailability(course=course, available=not predecessors[course.id],
                               blocked_by=predecessors[course.id], complete=course.id in record.completed,
                               session_id=record.study_sessions.get(course.id))
            for course in record.curriculum.proposal.courses
        ), active=record.active, revision=record.revision,
            next_action="open_course" if record.active else "get_active_curriculum",
        )

    @staticmethod
    def _validate_identity(learner_id: str, request_id: str) -> None:
        if not learner_id.strip() or not request_id.strip():
            raise CurriculumIssue(Issue(code="missing_input", reason="Learner and request references are required"))

    def _run(
        self, claim: Operation, request: WorkerRequest, result_type: type[Result],
        invoke: Callable[[], WorkerResult], expected_goal: str, expected_direction: str | None = None,
        *, finish: Callable[[Operation, Result], str] | None = None,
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
                if isinstance(payload, ReplanProposal):
                    if not payload.rationale.strip():
                        raise ValueError("Planner did not provide a revision rationale")
                    payload = payload.proposal
                if isinstance(payload, CurriculumProposal):
                    payload.check_demonstration_requirements()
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
            accepted = result_type.model_validate_json((finish or self.repository.finish)(claim, report))
        if accepted.issue is not None:
            raise CurriculumIssue(accepted.issue)
        return accepted
