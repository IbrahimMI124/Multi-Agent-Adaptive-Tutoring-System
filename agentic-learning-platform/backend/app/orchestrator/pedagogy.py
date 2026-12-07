"""Select versioned teaching instructions from accepted Tutor reports."""

from typing import Literal

from ..agents.learning_context.schemas import ContextRecord
from ..agents.tutor.schemas import AdvisoryAction, Strategy
from ..contracts.common import Contract

GUIDED_PRACTICE = Strategy(
    id="guided_practice", version=1,
    instructions="Ask the learner to try a task on the assigned objective, then respond with formative feedback.",
)
GUIDED_QUESTIONING = Strategy(
    id="guided_questioning", version=1,
    instructions="Ask one focused question about the objective. Offer one progressive hint at a time as needed.",
)
WORKED_EXAMPLE = Strategy(
    id="worked_example", version=1,
    instructions="Walk through an analogous problem, then give the learner a separate task to try.",
)
STRATEGIES = {strategy.id: strategy for strategy in (GUIDED_PRACTICE, GUIDED_QUESTIONING, WORKED_EXAMPLE)}


class StrategyChange(Contract):
    objective_id: str
    turn_id: str
    previous: Strategy
    selected: Strategy
    signal: Literal["learner_request", "repeated_difficulty"]
    reason: str


def select_strategy(
    context: ContextRecord, current: Strategy, changes: tuple[StrategyChange, ...],
    advice: AdvisoryAction, requested: bool,
) -> StrategyChange | None:
    selected = STRATEGIES.get(advice.strategy_id or "")
    if (
        advice.action != "reconsider_strategy" or selected is None or selected.id == current.id
        or not advice.reason.strip()
    ):
        return None
    latest = context.transcript[-1]
    if requested:
        signal = "learner_request"
    else:
        recent_turn_ids = set()
        last_switch = changes[-1].turn_id if changes else None
        for turn in reversed(context.transcript):
            if turn.turn_id == last_switch:
                break
            if turn.objective_id == latest.objective_id:
                recent_turn_ids.add(turn.turn_id)
        difficulties = {
            entry.origin_id for entry in context.evidence
            if entry.kind == "tutor_observation" and entry.status == "difficulty"
            and entry.objective_id == latest.objective_id and entry.origin_id in recent_turn_ids
        }
        if len(difficulties) < 2 or latest.turn_id not in difficulties:
            return None
        signal = "repeated_difficulty"
    return StrategyChange(
        objective_id=latest.objective_id, turn_id=latest.turn_id, previous=current,
        selected=selected, signal=signal, reason=advice.reason,
    )
