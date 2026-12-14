"""Validate and apply a scoped teaching turn."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4

from pydantic import Field, model_validator

from ..agents.learning_context.agent import append_turn, refresh_summary, tutor_snapshot
from ..agents.learning_context.schemas import ContextRecord
from ..agents.planner.schemas import FamiliarityQuestion
from ..agents.tutor.agent import Tutor
from ..agents.tutor.schemas import (
    Exercise, LearnerInput, Remediation, Strategy, TeachInput, TeachRequest, TeachResult,
)
from ..contracts.common import Contract, Issue, References
from ..contracts.events import Evidence, TranscriptTurn, TutorHandoff
from ..contracts.models import Objective, StudyRecommendation
from .objective_navigation import AdvanceSuggestion, practice_fingerprint, retain_exercise
from .pedagogy import StrategyChange, current_instructions, select_strategy


class TeachingSession(Contract):
    context: ContextRecord
    objective: Objective | None
    assignment: tuple[StudyRecommendation, ...]
    assignment_revision: int = Field(ge=1)
    strategy: Strategy
    strategy_changes: tuple[StrategyChange, ...] = ()
    pending_exercise: Exercise | None = None
    pending_exercise_fresh: bool = False
    seen_practice_exercise_ids: tuple[str, ...] = ()
    seen_practice_prompts: tuple[str, ...] = ()
    advance_suggestion: AdvanceSuggestion | None = None
    remediation: Remediation | None = None
    remediation_feedback_by_objective: dict[str, str] = Field(default_factory=dict)
    familiarity_question: FamiliarityQuestion | None = None
    familiarity_question_ids: tuple[str, ...] = Field(default=(), max_length=2)
    skipped_instruction_objective_ids: tuple[str, ...] = ()
    familiarity_note: str | None = None
    ready_for_assessment: bool = False
    course_complete: bool = False

    @model_validator(mode="after")
    def active_assignment(self):
        if self.objective is not None and not self.assignment:
            raise ValueError("An active objective requires a saved study assignment")
        return self

    @property
    def instruction_finished(self) -> bool:
        return self.objective is None and bool(self.assignment)


@dataclass(frozen=True)
class TurnClaim:
    session: TeachingSession
    request: TeachRequest
    saved: TeachResult | None = None
    token: str | None = None


class TurnStore(Protocol):
    """Resolve an owned session, freeze requests, and apply a report once."""

    def reserve_turn(
        self,
        learner_id: str,
        session_id: str,
        request_id: str,
        learner_input: LearnerInput,
        build: Callable[[TeachingSession], TeachRequest],
    ) -> TurnClaim: ...

    def finish_turn(
        self, learner_id: str, claim: TurnClaim, result: TeachResult,
        updated: TeachingSession | None = None,
    ) -> TeachResult: ...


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
            if objective is None or objective.course_id != course_id or not any(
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
                    assignment_revision=session.assignment_revision, strategy=current_instructions(session.strategy),
                    context=tutor_snapshot(session.context, frozenset({objective.id})),
                    learner_input=learner_input, pending_exercise=session.pending_exercise,
                    remediation=(Remediation(missed_objective_ids=(objective.id,), feedback=(
                        session.remediation_feedback_by_objective.get(objective.id)
                        or (session.remediation.feedback if len(session.remediation.missed_objective_ids) == 1
                            else "Review this objective and try a fresh practice task.")
                    )) if session.remediation and objective.id in session.remediation.missed_objective_ids else None),
                    approved_sources=objective.sources,
                ),
            )

        claim = self.store.reserve_turn(learner_id, session_id, request_id, learner_input, build)
        if claim.saved is not None:
            return claim.saved
        session, request = claim.session, claim.request
        envelope = dict(request_id=request.request_id, action=request.action, references=request.references)

        def reject(code: str, reason: str) -> TeachResult:
            result = TeachResult(**envelope, issue=Issue(code=code, reason=reason, retryable=True))
            return self.store.finish_turn(learner_id, claim, result)

        try:
            raw = self.tutor.teach_turn(request)
            if not isinstance(raw, TeachResult):
                return reject("invalid_output", "Tutor did not return a teaching report")
            result = TeachResult.model_validate_json(raw.model_dump_json())
        except TimeoutError:
            return reject("unavailable", "Tutor timed out")
        except ValueError:
            return reject("invalid_output", "Tutor returned an invalid teaching report")

        if not result.matches(request):
            return reject("invalid_output", "Tutor references did not match the turn")
        if result.issue is not None:
            return self.store.finish_turn(learner_id, claim, result)
        output = result.output
        assert output is not None
        objective_id = request.payload.objective.id
        turn_id = request.references.turn_id
        assert turn_id is not None

        allowed_sources = {source.source_id: source for source in request.payload.approved_sources}
        pending_id = session.pending_exercise.id if session.pending_exercise else None
        if (
            output.objective_id != objective_id
            or (output.pending_exercise is not None and output.pending_exercise.objective_id != objective_id)
            or any(allowed_sources.get(ref.source_id) != ref for ref in output.source_references)
            or not output.source_use.keys() <= {ref.source_id for ref in output.source_references}
            or set(output.recommended_next_action.objective_ids) != {objective_id}
            or any(
                o.objective_id != objective_id or o.turn_id != turn_id
                or (o.exercise_id is not None and o.exercise_id != pending_id)
                for o in output.observations
            )
        ):
            return reject("invalid_output", "Tutor report exceeded its assigned scope")

        answered = learner_input.kind == "exercise_answer"
        try:
            pending = retain_exercise(session.pending_exercise, output.pending_exercise, answered)
        except ValueError as exc:
            return reject("invalid_output", str(exc))
        if pending != output.pending_exercise:
            output = output.model_copy(update={"pending_exercise": pending})
            result = result.model_copy(update={"output": output})

        seen = session.seen_practice_prompts
        seen_ids = session.seen_practice_exercise_ids
        if session.pending_exercise is not None:
            seen = tuple(dict.fromkeys((*seen, practice_fingerprint(session.pending_exercise))))
            seen_ids = tuple(dict.fromkeys((*seen_ids, session.pending_exercise.id)))
        fresh = False
        if pending is not None:
            fingerprint = practice_fingerprint(pending)
            if pending.id == pending_id:
                fresh = session.pending_exercise_fresh
            else:
                if pending.id in seen_ids:
                    return reject("invalid_output", "A new exercise must have a fresh identifier")
                fresh = fingerprint not in seen
                seen_ids += (pending.id,)
                if fresh:
                    seen += (fingerprint,)

        advice = output.recommended_next_action
        suggestion = None
        if (
            answered and pending is None and session.pending_exercise_fresh
            and session.pending_exercise is not None and not session.pending_exercise.assistance_history
            and advice.action == "offer_next_objective" and advice.reason.strip()
            and any(
                observation.kind == "demonstrated_practice" and observation.exercise_id == pending_id
                and observation.assistance == "independent" and observation.evidence.strip()
                for observation in output.observations
            )
        ):
            suggestion = AdvanceSuggestion(objective_id=objective_id, turn_id=turn_id, reason=advice.reason)

        turn = TranscriptTurn(
            turn_id=turn_id, objective_id=objective_id, learner_input=learner_input.text, reply=output.reply,
            source_references=output.source_references, source_use=output.source_use,
            handoff=TutorHandoff(
                assignment_revision=request.payload.assignment_revision,
                strategy_id=request.payload.strategy.id, strategy_version=request.payload.strategy.version,
                supplied_source_count=len(request.payload.approved_sources),
                prior_evidence_count=len(request.payload.context.evidence),
                observation_count=len(output.observations), advisory_action=advice.action,
                evidence_types=tuple(dict.fromkeys(observation.kind for observation in output.observations)),
            ),
        )
        evidence = tuple(
            Evidence(
                id=f"{turn_id}:{i}", kind="tutor_observation", origin_id=turn_id,
                course_id=session.context.course_id, curriculum_version=session.context.curriculum_version,
                objective_id=objective_id, status=observation.kind, basis=observation.evidence,
                assistance=observation.assistance,
                exercise_id=observation.exercise_id if answered else None,
            )
            for i, observation in enumerate(output.observations)
        )
        context = append_turn(session.context, turn, evidence)
        change = select_strategy(
            context, request.payload.strategy, session.strategy_changes,
            output.recommended_next_action, learner_input.different_approach,
        )
        if change and turn.handoff:
            turn = turn.model_copy(update={"handoff": turn.handoff.model_copy(update={
                "next_strategy_id": change.selected.id,
                "strategy_change_signal": change.signal,
                "strategy_change_evidence_count": len(change.evidence_ids),
            })})
            context = context.model_copy(update={"transcript": (*context.transcript[:-1], turn)})
        updated = session.model_copy(update={
            "context": refresh_summary(context, objective_id),
            "pending_exercise": pending, "pending_exercise_fresh": fresh,
            "seen_practice_exercise_ids": seen_ids, "seen_practice_prompts": seen,
            "advance_suggestion": suggestion,
            "strategy": change.selected if change else request.payload.strategy,
            "strategy_changes": (*session.strategy_changes, change) if change else session.strategy_changes,
        })
        return self.store.finish_turn(learner_id, claim, result, updated)
