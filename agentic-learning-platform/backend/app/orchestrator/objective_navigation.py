"""Inputs and practice checks for an instructional objective transition."""

from hashlib import sha256

from pydantic import Field

from ..agents.tutor.schemas import Exercise
from ..contracts.common import Contract


class AdvanceSelection(Contract):
    assignment_revision: int = Field(ge=1)
    objective_id: str = Field(min_length=1, pattern=r"\S")
    set_aside_exercise_id: str | None = Field(default=None, min_length=1, pattern=r"\S")


class AdvanceSuggestion(Contract):
    objective_id: str
    turn_id: str
    reason: str


def practice_fingerprint(exercise: Exercise) -> str:
    normalized = " ".join(exercise.prompt.casefold().split())
    return f"{exercise.objective_id}:{sha256(normalized.encode()).hexdigest()}"


def retain_exercise(
    previous: Exercise | None, proposed: Exercise | None, answered: bool,
) -> Exercise | None:
    if previous is None:
        return proposed
    if proposed is None:
        return None if answered else previous
    if proposed.id != previous.id:
        if answered:
            return proposed
        raise ValueError("The pending exercise has not been answered or set aside")
    recorded_help = previous.assistance_history
    if proposed.prompt != previous.prompt or proposed.assistance_history[:len(recorded_help)] != recorded_help:
        raise ValueError("The pending exercise and its recorded assistance must be preserved")
    return proposed
