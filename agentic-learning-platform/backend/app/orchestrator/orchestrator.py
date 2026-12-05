"""One replaceable teaching slice for the component integration harness."""

from collections.abc import Callable
from typing import Protocol
from uuid import uuid4

from pydantic import Field

from ..agents.learning_context.agent import append_turn, tutor_snapshot
from ..agents.learning_context.schemas import ContextRecord
from ..agents.tutor.agent import Tutor
from ..agents.tutor.schemas import (
    Exercise, LearnerInput, Remediation, Strategy, TeachInput, TeachOutput, TeachRequest, TeachResult,
)
from ..contracts.common import Contract, Issue, References
from ..contracts.events import Evidence, TranscriptTurn
from ..contracts.models import Objective, StudyRecommendation


class TeachingSession(Contract):
    context: ContextRecord
    objective: Objective
    assignment: tuple[StudyRecommendation, ...] = Field(min_length=1)
    assignment_revision: int = Field(ge=1)
    strategy: Strategy
    pending_exercise: Exercise | None = None
    remediation: Remediation | None = None


class TurnStore(Protocol):
    """Resolve an owned session, keep frozen requests, and atomically accept a turn."""

    def reserve_turn(
        self,
        learner_id: str,
        session_id: str,
        request_id: str,
        learner_input: LearnerInput,
        build: Callable[[TeachingSession], TeachRequest],
    ) -> tuple[TeachingSession, TeachRequest, TeachOutput | None]: ...

    def accept_turn(
        self, learner_id: str, request: TeachRequest, expected: TeachingSession,
        updated: TeachingSession, output: TeachOutput,
    ) -> TeachOutput: ...


class Orchestrator:
    def __init__(self, store: TurnStore, tutor: Tutor):
        self.store = store
        self.tutor = tutor

    def teach_turn(
        self, learner_id: str, session_id: str, request_id: str, learner_input: LearnerInput,
    ) -> TeachResult:
        def build(session: TeachingSession) -> TeachRequest:
            if learner_input.kind == "exercise_answer" and (
                session.pending_exercise is None or learner_input.exercise_id != session.pending_exercise.id
            ):
                raise ValueError("Exercise answer does not match the pending exercise")
            objective = session.objective
            course_id = session.context.course_id
            if objective.course_id != course_id or not any(
                assignment.course_id == course_id
                and objective.id in assignment.objective_ids
                and assignment.action in ("study", "review")
                for assignment in session.assignment
            ):
                raise ValueError("Active objective must belong to the saved study or review assignment")
            return TeachRequest(
                request_id=request_id,
                action="teach_turn",
                references=References(
                    curriculum_version=session.context.curriculum_version, course_id=course_id,
                    session_id=session_id, turn_id=str(uuid4()),
                ),
                payload=TeachInput(
                    objective=objective, assignment=session.assignment,
                    assignment_revision=session.assignment_revision, strategy=session.strategy,
                    context=tutor_snapshot(session.context, frozenset({objective.id})),
                    learner_input=learner_input, pending_exercise=session.pending_exercise,
                    remediation=session.remediation, approved_sources=objective.sources,
                ),
            )

        session, request, saved = self.store.reserve_turn(
            learner_id, session_id, request_id, learner_input, build,
        )
        envelope = dict(request_id=request.request_id, action=request.action, references=request.references)
        if saved is not None:
            return TeachResult(**envelope, output=saved)
        result = self.tutor.teach_turn(request)
        if not result.matches(request):
            return TeachResult(**envelope, issue=Issue(code="invalid_output", reason="Tutor references did not match the turn"))
        if result.issue is not None:
            return result
        output = result.output
        assert output is not None
        objective_id = session.objective.id
        turn_id = request.references.turn_id
        assert turn_id is not None

        allowed_sources = {source.source_id for source in request.payload.approved_sources}
        pending_id = session.pending_exercise.id if session.pending_exercise else None
        if (
            output.objective_id != objective_id
            or (output.pending_exercise is not None and output.pending_exercise.objective_id != objective_id)
            or any(ref.source_id not in allowed_sources for ref in output.source_references)
            or set(output.recommended_next_action.objective_ids) != {objective_id}
            or any(
                o.objective_id != objective_id or o.turn_id != turn_id
                or (o.exercise_id is not None and o.exercise_id != pending_id)
                for o in output.observations
            )
        ):
            return TeachResult(**envelope, issue=Issue(code="invalid_output", reason="Tutor report exceeded its assigned scope"))

        turn = TranscriptTurn(
            turn_id=turn_id, objective_id=objective_id, learner_input=learner_input.text, reply=output.reply,
        )
        evidence = tuple(
            Evidence(
                id=f"{turn_id}:{i}", kind="tutor_observation", origin_id=turn_id,
                course_id=session.context.course_id, curriculum_version=session.context.curriculum_version,
                objective_id=objective_id, status=observation.kind, basis=observation.evidence,
                assistance=observation.assistance,
            )
            for i, observation in enumerate(output.observations)
        )
        updated = session.model_copy(update={
            "context": append_turn(session.context, turn, evidence),
            "pending_exercise": output.pending_exercise,
        })
        accepted = self.store.accept_turn(learner_id, request, session, updated, output)
        return TeachResult(**envelope, output=accepted)
