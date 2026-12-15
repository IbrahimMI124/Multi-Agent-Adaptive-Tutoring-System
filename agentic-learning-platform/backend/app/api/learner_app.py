"""Authenticated HTTP boundary for the implemented curriculum and study slices."""

from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from starlette.exceptions import HTTPException

from ..agents.assessment.agent import AssessmentEngine
from ..agents.assessment.schemas import Answer, Presentation, Scope
from ..agents.planner.agent import Planner
from ..agents.planner.schemas import Clarification, FamiliarityQuestion
from ..agents.tutor.agent import Tutor
from ..agents.tutor.schemas import Exercise, LearnerInput
from ..contracts.common import Contract, Issue
from ..contracts.events import SourceUse, TranscriptTurn
from ..contracts.models import ObjectiveStatus, SourceReference
from ..db.assessment_repository import AssessmentRepository
from ..db.database import OrchestratorDatabase
from ..db.repositories import CurriculumIssue, CurriculumRepository
from ..db.study_repository import StudyHistory, StudyRepository
from ..orchestrator.assessment import AssessmentWorkflow
from ..orchestrator.assessment_state import (
    AssessmentIssueReceipt, Attempt, AttemptStatus, ReportSelection, StartSelection,
)
from ..orchestrator.familiarity import FamiliarityReply
from ..orchestrator.objective_navigation import AdvanceSelection, AdvanceSuggestion
from ..orchestrator.orchestrator import Orchestrator, TeachingSession
from ..orchestrator.study import CourseStudy
from ..orchestrator.workflows import BuildSelection, CurriculumWorkflow, Preview, ReplanSelection, Roadmap
from .users import LearnerSessions

STUDY_ASSETS = Path(__file__).resolve().parents[1] / "study_workspace"

NextStudyAction = Literal[
    "answer_exercise", "teach_turn", "respond_to_familiarity", "start_completion_assessment",
    "start_verification", "resume_assessment", "course_complete", "advance_objective", "finish_study",
    "get_active_curriculum",
]


class Mutation(Contract):
    request_id: str = Field(min_length=1, max_length=160, pattern=r"\S")


class GoalBody(Mutation):
    goal: str = Field(min_length=1, max_length=4000)
    clarifications: tuple[str, ...] = ()


class BuildBody(Mutation):
    preview_id: str = Field(min_length=1)
    selected_direction: str | None = None


class ReplanBody(Mutation, ReplanSelection):
    pass


class EntryBody(Mutation):
    start_as_planned: bool


class FamiliarityBody(Mutation, FamiliarityReply):
    pass


class TurnBody(Mutation, LearnerInput):
    pass


class FinishBody(Mutation):
    assignment_revision: int = Field(ge=1)


class AdvanceBody(Mutation, AdvanceSelection):
    pass


class StartBody(Mutation, StartSelection):
    pass


class SubmitBody(Mutation):
    answers: tuple[Answer, ...]


class ReportBody(Mutation, ReportSelection):
    pass


class ObjectiveView(Contract):
    objective_id: str
    status: ObjectiveStatus
    basis: str
    item_count: int
    coverage_note: str | None = None


class AttemptView(Contract):
    attempt_id: str
    session_id: str
    curriculum_version: int
    curriculum_active: bool
    course_id: str
    status: AttemptStatus
    scope: Scope
    presentation: Presentation | None
    outcome: str | None
    feedback: str | None
    objective_evidence: tuple[ObjectiveView, ...]
    review_objective_ids: tuple[str, ...]
    course_complete: bool
    issue: Issue | None
    next_action: str


def public_attempt(attempt: Attempt, *, curriculum_active: bool, retry_available: bool = False) -> AttemptView:
    grade = attempt.result
    if attempt.status in ("preparing", "grading"):
        action = "retry_assessment" if retry_available else "resume_assessment"
    elif not curriculum_active:
        action = "get_active_curriculum"
    elif attempt.status == "open":
        action = "submit_assessment"
    elif attempt.course_complete:
        action = "course_complete"
    elif attempt.review_objective_ids:
        action = "review"
    else:
        action = "resume_session"
    return AttemptView(
        attempt_id=attempt.id, session_id=attempt.session_id, course_id=attempt.course_id,
        curriculum_version=attempt.curriculum_version, curriculum_active=curriculum_active,
        status=attempt.status, scope=attempt.scope,
        presentation=attempt.prepared.presentation if attempt.prepared else None,
        outcome=grade.outcome if grade else None, feedback=grade.feedback if grade else None,
        objective_evidence=tuple(ObjectiveView(
            objective_id=entry.objective_id, status=entry.status, basis=entry.basis, item_count=entry.item_count,
            coverage_note="This result is based on one item for the objective." if entry.item_count == 1 else None,
        ) for entry in grade.objective_evidence) if grade else (),
        review_objective_ids=attempt.review_objective_ids, course_complete=attempt.course_complete,
        issue=attempt.issue, next_action=action,
    )


class ReviewGuidance(Contract):
    objective_ids: tuple[str, ...]
    reason: str


class StudyView(Contract):
    session_id: str
    curriculum_version: int
    curriculum_active: bool
    course_id: str
    objective_id: str | None
    assignment_objective_ids: tuple[str, ...]
    review_guidance: tuple[ReviewGuidance, ...]
    assignment_revision: int
    strategy_id: str
    strategy_version: int
    recent_turns: tuple[TranscriptTurn, ...]
    transcript_count: int
    pending_exercise: Exercise | None
    advance_suggestion: AdvanceSuggestion | None
    familiarity_question: FamiliarityQuestion | None
    familiarity_note: str | None
    skipped_instruction_objective_ids: tuple[str, ...]
    active_attempt_id: str | None
    assessment_attempt_ids: tuple[str, ...]
    course_complete: bool
    next_action: NextStudyAction


class TranscriptPage(Contract):
    turns: tuple[TranscriptTurn, ...]
    next_before: str | None


class AbandonView(Contract):
    attempt: AttemptView
    study: StudyView


class TurnView(Contract):
    turn_id: str
    objective_id: str
    reply: str
    source_references: tuple[SourceReference, ...]
    source_use: dict[str, SourceUse]
    pending_exercise: Exercise | None
    advance_suggestion: AdvanceSuggestion | None
    next_action: NextStudyAction


def next_study_action(exercise: Exercise | None) -> NextStudyAction:
    return "answer_exercise" if exercise is not None else "teach_turn"


def public_study(state: TeachingSession, history: StudyHistory) -> StudyView:
    if history.active_attempt_id is not None:
        next_action = "resume_assessment"
    elif not history.curriculum_active:
        next_action = "get_active_curriculum"
    elif state.course_complete:
        next_action = "course_complete"
    elif state.familiarity_question is not None:
        next_action = "respond_to_familiarity"
    elif state.ready_for_assessment or not state.assignment:
        next_action = "start_verification" if state.remediation else "start_completion_assessment"
    elif state.instruction_finished:
        next_action = "finish_study"
    elif state.advance_suggestion is not None:
        next_action = "advance_objective"
    else:
        next_action = next_study_action(state.pending_exercise)
    return StudyView(
        session_id=state.context.session_id, curriculum_version=state.context.curriculum_version,
        curriculum_active=history.curriculum_active,
        course_id=state.context.course_id, objective_id=state.objective.id if state.objective else None,
        assignment_objective_ids=tuple(oid for item in state.assignment for oid in item.objective_ids),
        review_guidance=tuple(
            ReviewGuidance(objective_ids=item.objective_ids, reason=item.reason)
            for item in state.assignment if item.action == "review" and state.remediation is not None
        ),
        assignment_revision=state.assignment_revision, strategy_id=state.strategy.id,
        strategy_version=state.strategy.version, recent_turns=state.context.transcript[-8:],
        transcript_count=len(state.context.transcript),
        pending_exercise=state.pending_exercise, familiarity_question=state.familiarity_question,
        advance_suggestion=state.advance_suggestion if next_action == "advance_objective" else None,
        familiarity_note=state.familiarity_note,
        skipped_instruction_objective_ids=state.skipped_instruction_objective_ids,
        active_attempt_id=history.active_attempt_id, assessment_attempt_ids=history.assessment_attempt_ids,
        course_complete=state.course_complete, next_action=next_action,
    )


def create_learner_app(
    database: OrchestratorDatabase, accounts: Mapping[str, str], planner: Planner, tutor: Tutor,
    assessment_engine: AssessmentEngine, *, worker_lease_seconds: float = 30,
    planner_lease_seconds: float | None = None,
    workspace_status: Mapping[str, str] | None = None,
) -> FastAPI:
    app = FastAPI(
        title="Adaptive Tutoring learner API",
        version="0.1.3",
        description="Authenticated curriculum, tutoring, assessment, and course progression.",
    )
    sessions = LearnerSessions(database, accounts)
    app.include_router(sessions.router())
    operations = CurriculumRepository(database, lease_seconds=worker_lease_seconds)
    curriculum_operations = operations
    if planner_lease_seconds is not None:
        curriculum_operations = CurriculumRepository(database, lease_seconds=planner_lease_seconds)
    curriculum = CurriculumWorkflow(curriculum_operations, planner)
    store = StudyRepository(operations)
    study = CourseStudy(store, planner)
    teaching = Orchestrator(store, tutor)
    attempts = AssessmentRepository(operations)
    assessment = AssessmentWorkflow(attempts, assessment_engine, planner)

    def study_view(learner_id: str, state: TeachingSession) -> StudyView:
        return public_study(state, store.history(learner_id, state))

    def attempt_view(learner_id: str, attempt: Attempt) -> AttemptView:
        pending = attempt.status in ("preparing", "grading")
        return public_attempt(
            attempt, curriculum_active=operations.is_active(learner_id, attempt.curriculum_version),
            retry_available=pending and attempts.can_retry(learner_id, attempt),
        )

    learner = Depends(sessions.require_learner)
    actions = APIRouter()

    def issue_response(request: Request, issue: Issue, status: int) -> JSONResponse:
        body = {"issue": issue.model_dump(), "next_action": "retry" if issue.retryable else None}
        if request.url.path.startswith("/actions/"):
            # LibreChat drops non-2xx Action response bodies.
            return JSONResponse({**body, "http_status": status})
        return JSONResponse(body, status_code=status)

    @app.middleware("http")
    async def private_responses(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_issue(request: Request, error: RequestValidationError):
        if request.url.path.startswith("/actions/"):
            return issue_response(request, Issue(
                code="invalid_request", reason="Check the required Action fields and try again.",
            ), 422)
        if request.url.path == "/auth/session":
            return JSONResponse({"detail": "Invalid learner sign-in"}, status_code=422)
        return await request_validation_exception_handler(request, error)

    @app.exception_handler(CurriculumIssue)
    async def workflow_issue(request: Request, error: CurriculumIssue) -> JSONResponse:
        issue = error.issue
        status = {
            "missing_input": 400, "invalid_reference": 404, "conflict": 409,
            "unavailable": 503, "invalid_output": 502,
        }.get(issue.code, 422)
        return issue_response(request, issue, status)

    @app.exception_handler(HTTPException)
    async def action_http_issue(request: Request, error: HTTPException):
        if request.url.path.startswith("/actions/") and error.status_code in (401, 403, 404):
            code, reason = {
                401: ("unauthenticated", "The study credential has expired or is missing. Refresh the private agent binding."),
                403: ("forbidden", "This study Action is not allowed."),
                404: ("invalid_reference", "The requested study resource is unavailable."),
            }[error.status_code]
            return issue_response(request, Issue(code=code, reason=reason), error.status_code)
        return await http_exception_handler(request, error)

    app.mount("/study-assets", StaticFiles(directory=STUDY_ASSETS), name="study-assets")

    @app.get("/study", include_in_schema=False)
    def study_workspace():
        return FileResponse(STUDY_ASSETS / "index.html", headers={
            "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                                       "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
            "Referrer-Policy": "no-referrer",
        })

    @app.get("/study/status", include_in_schema=False)
    def study_workspace_status(_learner_id: str = learner):
        return dict(workspace_status or {})

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @actions.post("/goal-previews")
    def preview(body: GoalBody, learner_id: str = learner) -> Preview | Clarification:
        return curriculum.preview_goal(learner_id, body.request_id, body.goal, body.clarifications)

    @actions.post("/curricula")
    def build(body: BuildBody, learner_id: str = learner) -> Roadmap:
        selection = BuildSelection(preview_id=body.preview_id, selected_direction=body.selected_direction)
        return curriculum.build_curriculum(learner_id, body.request_id, selection)

    @actions.get("/curricula/active")
    def active_roadmap(learner_id: str = learner) -> Roadmap:
        return curriculum.get_curriculum(learner_id)

    @actions.get("/curricula/{version}")
    def roadmap(version: int, learner_id: str = learner) -> Roadmap:
        return curriculum.get_curriculum(learner_id, version)

    @actions.post("/curricula/{version}/replan")
    def replan(version: int, body: ReplanBody, learner_id: str = learner) -> Roadmap:
        selection = ReplanSelection.model_validate(body.model_dump(exclude={"request_id"}))
        return curriculum.replan_curriculum(learner_id, body.request_id, version, selection)

    @actions.post("/curricula/{version}/courses/{course_id}/sessions")
    def enter(version: int, course_id: str, body: EntryBody, learner_id: str = learner) -> StudyView:
        return study_view(learner_id, study.open_course(
            learner_id, body.request_id, version, course_id, start_as_planned=body.start_as_planned,
        ))

    @actions.get("/sessions/{session_id}")
    def resume(session_id: str, learner_id: str = learner) -> StudyView:
        return study_view(learner_id, study.resume_session(learner_id, session_id))

    @app.get("/sessions/{session_id}/transcript", include_in_schema=False)
    def transcript(session_id: str, before: str, learner_id: str = learner,
                   limit: int = Query(default=8, ge=1, le=24)) -> TranscriptPage:
        turns = study.resume_session(learner_id, session_id).context.transcript
        end = next((index for index, turn in enumerate(turns) if turn.turn_id == before), None)
        if end is None:
            raise CurriculumIssue(Issue(code="invalid_reference", reason="The transcript cursor is unavailable."))
        start = max(0, end - limit)
        return TranscriptPage(turns=turns[start:end], next_before=turns[start].turn_id if start else None)

    @actions.post("/sessions/{session_id}/familiarity")
    def familiarity(session_id: str, body: FamiliarityBody, learner_id: str = learner) -> StudyView:
        reply = FamiliarityReply.model_validate(body.model_dump(exclude={"request_id"}))
        return study_view(learner_id, study.respond_to_familiarity(learner_id, session_id, body.request_id, reply))

    @actions.post("/sessions/{session_id}/turns")
    def turn(session_id: str, body: TurnBody, learner_id: str = learner) -> TurnView:
        inputs = LearnerInput.model_validate(body.model_dump(exclude={"request_id"}))
        result = teaching.teach_turn(learner_id, session_id, body.request_id, inputs)
        if result.issue is not None:
            raise CurriculumIssue(result.issue)
        output = result.output
        turn_id = result.references.turn_id
        if output is None or turn_id is None:
            raise CurriculumIssue(Issue(code="invalid_output", reason="Tutor reply is missing its turn reference"))
        suggestion = None
        if output.recommended_next_action.action == "offer_next_objective":
            state = study_view(learner_id, study.resume_session(learner_id, session_id))
            if state.advance_suggestion and state.advance_suggestion.turn_id == turn_id:
                suggestion = state.advance_suggestion
        return TurnView(
            turn_id=turn_id, objective_id=output.objective_id, reply=output.reply,
            source_references=output.source_references, source_use=output.source_use,
            pending_exercise=output.pending_exercise,
            advance_suggestion=suggestion,
            next_action="advance_objective" if suggestion else next_study_action(output.pending_exercise),
        )

    @actions.post("/sessions/{session_id}/advance-objective")
    def advance(session_id: str, body: AdvanceBody, learner_id: str = learner) -> StudyView:
        selection = AdvanceSelection.model_validate(body.model_dump(exclude={"request_id"}))
        return study_view(learner_id, study.advance_objective(learner_id, body.request_id, session_id, selection))

    @actions.post("/sessions/{session_id}/finish-study")
    def finish(session_id: str, body: FinishBody, learner_id: str = learner) -> StudyView:
        return study_view(learner_id, assessment.finish_study(
            learner_id, body.request_id, session_id, body.assignment_revision,
        ))

    @actions.post("/sessions/{session_id}/assessments")
    def start(session_id: str, body: StartBody, learner_id: str = learner) -> AttemptView:
        selection = StartSelection(purpose=body.purpose, objective_ids=body.objective_ids)
        return attempt_view(learner_id, assessment.start(learner_id, body.request_id, session_id, selection))

    @actions.get("/attempts/{attempt_id}")
    def get_attempt(attempt_id: str, learner_id: str = learner) -> AttemptView:
        return attempt_view(learner_id, assessment.get(learner_id, attempt_id))

    @actions.post("/attempts/{attempt_id}/submission")
    def submit(attempt_id: str, body: SubmitBody, learner_id: str = learner) -> AttemptView:
        return attempt_view(learner_id, assessment.submit(learner_id, body.request_id, attempt_id, body.answers))

    @actions.post("/attempts/{attempt_id}/retry")
    def retry(attempt_id: str, body: Mutation, learner_id: str = learner) -> AttemptView:
        return attempt_view(learner_id, assessment.retry(learner_id, body.request_id, attempt_id))

    @actions.post("/attempts/{attempt_id}/abandon")
    def abandon(attempt_id: str, body: Mutation, learner_id: str = learner) -> AbandonView:
        attempt = assessment.abandon(learner_id, body.request_id, attempt_id)
        state = study.resume_session(learner_id, attempt.session_id)
        return AbandonView(attempt=attempt_view(learner_id, attempt), study=study_view(learner_id, state))

    @actions.post("/attempts/{attempt_id}/issues")
    def report_issue(attempt_id: str, body: ReportBody, learner_id: str = learner) -> AssessmentIssueReceipt:
        selection = ReportSelection(item_id=body.item_id, reason=body.reason)
        return assessment.report_issue(learner_id, body.request_id, attempt_id, selection)

    app.include_router(actions)
    app.include_router(actions, prefix="/actions", include_in_schema=False)
    return app
