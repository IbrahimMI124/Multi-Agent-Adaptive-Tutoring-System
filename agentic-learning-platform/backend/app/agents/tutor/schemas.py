from typing import Literal

from pydantic import Field, model_validator

from ...contracts.common import Contract, WorkerRequest, WorkerResult
from ...contracts.events import Assistance, SourceUse
from ...contracts.models import Objective, SourceReference, StudyRecommendation
from ..learning_context.schemas import TutorContext

PracticeHelp = Literal["hinted", "worked_example"]
NextTutorAction = Literal[
    "continue", "practice", "review", "reconsider_strategy", "offer_assessment", "offer_next_objective",
]


class Strategy(Contract):
    id: str
    version: int = Field(ge=1)
    instructions: str = Field(min_length=1)


class Exercise(Contract):
    id: str
    objective_id: str
    prompt: str
    assistance_history: tuple[PracticeHelp, ...] = ()


class LearnerInput(Contract):
    kind: Literal["start", "message", "exercise_answer"]
    text: str = ""
    exercise_id: str | None = None
    different_approach: bool = False

    @model_validator(mode="after")
    def check_input(self):
        if (self.kind == "exercise_answer") != (self.exercise_id is not None):
            raise ValueError("Only exercise answers include an exercise ID")
        if self.kind != "start" and not self.text.strip():
            raise ValueError("A message or answer is required")
        return self


class Remediation(Contract):
    missed_objective_ids: tuple[str, ...] = Field(min_length=1)
    feedback: str


class TeachInput(Contract):
    objective: Objective
    assignment: tuple[StudyRecommendation, ...] = Field(min_length=1)
    assignment_revision: int = Field(ge=1)
    strategy: Strategy
    context: TutorContext
    learner_input: LearnerInput
    pending_exercise: Exercise | None = None
    remediation: Remediation | None = None
    approved_sources: tuple[SourceReference, ...] = ()


class Observation(Contract):
    objective_id: str
    turn_id: str
    exercise_id: str | None = None
    kind: str
    evidence: str
    assistance: Assistance | None = None


class AdvisoryAction(Contract):
    action: NextTutorAction
    objective_ids: tuple[str, ...] = Field(min_length=1)
    reason: str
    strategy_id: str | None = None


class TeachOutput(Contract):
    objective_id: str
    reply: str = Field(min_length=1)
    source_references: tuple[SourceReference, ...] = ()
    source_use: dict[str, SourceUse] = Field(default_factory=dict)
    observations: tuple[Observation, ...] = ()
    pending_exercise: Exercise | None = None
    recommended_next_action: AdvisoryAction


TeachRequest = WorkerRequest[Literal["teach_turn"], TeachInput]
TeachResult = WorkerResult[Literal["teach_turn"], TeachOutput]
