"""Provenance carried into private Learner Context."""

from typing import Literal

from pydantic import Field, model_validator

from .common import Contract
from .models import SourceReference

Assistance = Literal["independent", "hinted", "worked_example"]
EvidenceKind = Literal["self_report", "tutor_observation", "graded_assessment"]


class Evidence(Contract):
    id: str
    kind: EvidenceKind
    origin_id: str
    curriculum_version: int = Field(ge=1)
    course_id: str
    objective_id: str | None = None
    status: str
    basis: str
    assistance: Assistance | None = None
    exercise_id: str | None = None
    corrects_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def assistance_is_practice_provenance(self):
        if (self.assistance is not None or self.exercise_id is not None) and self.kind != "tutor_observation":
            raise ValueError("Practice provenance applies to Tutor observations")
        return self


class Preferences(Contract):
    language: str | None = None
    accessibility: tuple[str, ...] = ()
    explanation: tuple[str, ...] = ()


SourceUse = Literal["approved excerpt", "approved catalogue summary", "web search excerpt", "public page excerpt"]


class TutorHandoff(Contract):
    assignment_revision: int
    strategy_id: str
    strategy_version: int
    supplied_source_count: int = 0
    prior_evidence_count: int = 0
    observation_count: int
    advisory_action: str
    evidence_types: tuple[str, ...] = ()
    next_strategy_id: str | None = None
    strategy_change_signal: Literal["learner_request", "repeated_difficulty"] | None = None
    strategy_change_evidence_count: int = 0


class TranscriptTurn(Contract):
    turn_id: str
    objective_id: str
    learner_input: str
    reply: str
    source_references: tuple[SourceReference, ...] = ()
    source_use: dict[str, SourceUse] = Field(default_factory=dict)
    handoff: TutorHandoff | None = None
