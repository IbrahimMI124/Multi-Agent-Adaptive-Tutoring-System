"""Select versioned teaching instructions from accepted Tutor reports."""

from typing import Literal

from ..agents.learning_context.schemas import ContextRecord
from ..agents.tutor.schemas import AdvisoryAction, Strategy
from ..contracts.common import Contract

GUIDED_PRACTICE = Strategy(
    id="guided_practice", version=2,
    instructions=(
        "Ask for an attempt on a task aligned to the objective. Give feedback about the specific step or reasoning "
        "in the learner's work and suggest one next move. After assisted practice, offer a fresh task without cues."
    ),
)
GUIDED_QUESTIONING = Strategy(
    id="guided_questioning", version=2,
    instructions=(
        "Ask one focused question to elicit the learner's reasoning. Use their response to choose the smallest "
        "useful hint, then let them try the next step. Reduce help when their response shows progress."
    ),
)
WORKED_EXAMPLE = Strategy(
    id="worked_example", version=2,
    instructions=(
        "Walk through an analogous problem and ask the learner to explain why a key step works. Leave a step for "
        "the learner to complete as support fades, then offer a fresh task to try without help. Preserve which "
        "activities received help and keep the pending exercise's solution private."
    ),
)
STRATEGIES = {strategy.id: strategy for strategy in (GUIDED_PRACTICE, GUIDED_QUESTIONING, WORKED_EXAMPLE)}


class StrategyChange(Contract):
    objective_id: str
    turn_id: str
    previous: Strategy
    selected: Strategy
    signal: Literal["learner_request", "repeated_difficulty"]
    reason: str
    evidence_ids: tuple[str, ...] = ()


def current_instructions(saved: Strategy) -> Strategy:
    registered = STRATEGIES.get(saved.id)
    if registered is not None and registered.version > saved.version:
        return registered
    return saved


def select_strategy(
    context: ContextRecord, current: Strategy, changes: tuple[StrategyChange, ...],
    advice: AdvisoryAction, requested: bool,
) -> StrategyChange | None:
    suggested = STRATEGIES.get(advice.strategy_id or "") if advice.action == "reconsider_strategy" else None
    if advice.strategy_id and (suggested is None or suggested.id == current.id):
        return None

    latest = context.transcript[-1]
    evidence_ids = ()
    if requested:
        signal = "learner_request"
        reason = "The learner asked for a different teaching approach."
    else:
        recent_turn_ids = set()
        last_switch = changes[-1].turn_id if changes else None
        for turn in reversed(context.transcript):
            if turn.turn_id == last_switch:
                break
            if turn.objective_id == latest.objective_id:
                recent_turn_ids.add(turn.turn_id)
        difficulties = tuple(
            entry for entry in context.evidence
            if entry.kind == "tutor_observation" and entry.status == "difficulty"
            and entry.objective_id == latest.objective_id and entry.origin_id in recent_turn_ids
            and entry.basis.strip()
        )
        difficulty_turns = {entry.origin_id for entry in difficulties}
        practiced = any(entry.exercise_id is not None for entry in difficulties)
        distinct_dialogue = {" ".join(entry.basis.casefold().split()) for entry in difficulties}
        from_practice = len(difficulty_turns) >= 2 and practiced
        from_dialogue = len(difficulty_turns) >= 3 and len(distinct_dialogue) >= 3
        if latest.turn_id not in difficulty_turns or not (from_practice or from_dialogue):
            return None
        signal = "repeated_difficulty"
        reason = "The learner reported difficulty on several turns about this objective."
        evidence_ids = tuple(entry.id for entry in difficulties)

    fallback = GUIDED_QUESTIONING if current.id == WORKED_EXAMPLE.id else WORKED_EXAMPLE
    return StrategyChange(
        objective_id=latest.objective_id, turn_id=latest.turn_id, previous=current,
        selected=suggested or fallback, signal=signal, reason=reason, evidence_ids=evidence_ids,
    )
