"""Authenticated HTTP boundary for the implemented curriculum and study slices."""

from collections.abc import Mapping
from typing import Literal

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from pydantic import Field

from ..agents.planner.agent import Planner
from ..agents.planner.schemas import Clarification, FamiliarityQuestion
from ..agents.tutor.agent import Tutor
from ..agents.tutor.schemas import Exercise, LearnerInput
from ..contracts.common import Contract, Issue
from ..contracts.events import TranscriptTurn
from ..contracts.models import SourceReference
from ..db.database import OrchestratorDatabase
from ..db.repositories import CurriculumIssue, CurriculumRepository
from ..db.study_repository import StudyRepository
from ..orchestrator.familiarity import FamiliarityReply
from ..orchestrator.orchestrator import Orchestrator, TeachingSession
from ..orchestrator.study import CourseStudy
from ..orchestrator.workflows import BuildSelection, CurriculumWorkflow, Preview, Roadmap
from .users import LearnerSessions

NextStudyAction = Literal["answer_exercise", "teach_turn", "respond_to_familiarity", "start_completion_assessment"]


class Mutation(Contract):
    request_id: str = Field(min_length=1, max_length=160, pattern=r"\S")


class GoalBody(Mutation):
    goal: str = Field(min_length=1, max_length=4000)
    clarifications: tuple[str, ...] = ()


class BuildBody(Mutation):
    preview_id: str = Field(min_length=1)
    selected_direction: str | None = None


class EntryBody(Mutation):
    start_as_planned: bool


class FamiliarityBody(Mutation, FamiliarityReply):
    pass


class TurnBody(Mutation, LearnerInput):
    pass


class StudyView(Contract):
    session_id: str
    curriculum_version: int
    course_id: str
    objective_id: str | None
    assignment_objective_ids: tuple[str, ...]
    assignment_revision: int
    strategy_id: str
    strategy_version: int
    recent_turns: tuple[TranscriptTurn, ...]
    pending_exercise: Exercise | None
    familiarity_question: FamiliarityQuestion | None
    familiarity_note: str | None
    skipped_instruction_objective_ids: tuple[str, ...]
    next_action: NextStudyAction


class TurnView(Contract):
    turn_id: str
    objective_id: str
    reply: str
    source_references: tuple[SourceReference, ...]
    pending_exercise: Exercise | None
    next_action: NextStudyAction


def next_study_action(exercise: Exercise | None) -> NextStudyAction:
    return "answer_exercise" if exercise is not None else "teach_turn"


def public_study(state: TeachingSession) -> StudyView:
    if state.familiarity_question is not None:
        next_action = "respond_to_familiarity"
    elif state.objective is None:
        next_action = "start_completion_assessment"
    else:
        next_action = next_study_action(state.pending_exercise)
    return StudyView(
        session_id=state.context.session_id, curriculum_version=state.context.curriculum_version,
        course_id=state.context.course_id, objective_id=state.objective.id if state.objective else None,
        assignment_objective_ids=tuple(oid for item in state.assignment for oid in item.objective_ids),
        assignment_revision=state.assignment_revision, strategy_id=state.strategy.id,
        strategy_version=state.strategy.version, recent_turns=state.context.transcript[-8:],
        pending_exercise=state.pending_exercise, familiarity_question=state.familiarity_question,
        familiarity_note=state.familiarity_note,
        skipped_instruction_objective_ids=state.skipped_instruction_objective_ids, next_action=next_action,
    )


def create_learner_app(
    database: OrchestratorDatabase, accounts: Mapping[str, str], planner: Planner, tutor: Tutor,
) -> FastAPI:
    app = FastAPI(title="Adaptive Tutoring learner API")
    sessions = LearnerSessions(database, accounts)
    app.include_router(sessions.router())
    operations = CurriculumRepository(database)
    curriculum = CurriculumWorkflow(operations, planner)
    store = StudyRepository(operations)
    study = CourseStudy(store, planner)
    teaching = Orchestrator(store, tutor)
    learner = Depends(sessions.require_learner)

    @app.middleware("http")
    async def private_responses(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_issue(request: Request, error: RequestValidationError):
        if request.url.path == "/auth/session":
            return JSONResponse({"detail": "Invalid learner sign-in"}, status_code=422)
        return await request_validation_exception_handler(request, error)

    @app.exception_handler(CurriculumIssue)
    async def workflow_issue(_request: Request, error: CurriculumIssue) -> JSONResponse:
        issue = error.issue
        status = {
            "missing_input": 400, "invalid_reference": 404, "conflict": 409,
            "unavailable": 503, "invalid_output": 502,
        }.get(issue.code, 422)
        return JSONResponse(
            {"issue": issue.model_dump(), "next_action": "retry" if issue.retryable else None},
            status_code=status,
        )

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/goal-previews")
    def preview(body: GoalBody, learner_id: str = learner) -> Preview | Clarification:
        return curriculum.preview_goal(learner_id, body.request_id, body.goal, body.clarifications)

    @app.post("/curricula")
    def build(body: BuildBody, learner_id: str = learner) -> Roadmap:
        selection = BuildSelection(preview_id=body.preview_id, selected_direction=body.selected_direction)
        return curriculum.build_curriculum(learner_id, body.request_id, selection)

    @app.get("/curricula/{version}")
    def roadmap(version: int, learner_id: str = learner) -> Roadmap:
        return curriculum.get_curriculum(learner_id, version)

    @app.post("/curricula/{version}/courses/{course_id}/sessions")
    def enter(version: int, course_id: str, body: EntryBody, learner_id: str = learner) -> StudyView:
        return public_study(study.open_course(
            learner_id, body.request_id, version, course_id, start_as_planned=body.start_as_planned,
        ))

    @app.get("/sessions/{session_id}")
    def resume(session_id: str, learner_id: str = learner) -> StudyView:
        return public_study(study.resume_session(learner_id, session_id))

    @app.post("/sessions/{session_id}/familiarity")
    def familiarity(session_id: str, body: FamiliarityBody, learner_id: str = learner) -> StudyView:
        reply = FamiliarityReply.model_validate(body.model_dump(exclude={"request_id"}))
        return public_study(study.respond_to_familiarity(learner_id, session_id, body.request_id, reply))

    @app.post("/sessions/{session_id}/turns")
    def turn(session_id: str, body: TurnBody, learner_id: str = learner) -> TurnView:
        inputs = LearnerInput.model_validate(body.model_dump(exclude={"request_id"}))
        result = teaching.teach_turn(learner_id, session_id, body.request_id, inputs)
        if result.issue is not None:
            raise CurriculumIssue(result.issue)
        output = result.output
        turn_id = result.references.turn_id
        if output is None or turn_id is None:
            raise CurriculumIssue(Issue(code="invalid_output", reason="Tutor reply is missing its turn reference"))
        return TurnView(
            turn_id=turn_id, objective_id=output.objective_id, reply=output.reply,
            source_references=output.source_references, pending_exercise=output.pending_exercise,
            next_action=next_study_action(output.pending_exercise),
        )

    return app
