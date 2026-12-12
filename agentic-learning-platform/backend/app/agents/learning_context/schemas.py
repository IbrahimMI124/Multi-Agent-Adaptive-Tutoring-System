from pydantic import Field

from ...contracts.common import Contract
from ...contracts.events import Evidence, Preferences, TranscriptTurn


class Summary(Contract):
    session_id: str
    revision: int = Field(ge=1)
    through_turn_id: str
    text: str
    objective_id: str | None = None


class SummaryProposal(Contract):
    session_id: str
    base_revision: int = Field(ge=0)
    through_turn_id: str
    text: str
    objective_id: str | None = None


class TutorContext(Contract):
    preferences: Preferences
    evidence: tuple[Evidence, ...] = ()
    summary: Summary | None = None
    recent_turns: tuple[TranscriptTurn, ...] = ()


class ContextRecord(Contract):
    """Private record for an already authorized course session."""

    session_id: str
    curriculum_version: int = Field(ge=1)
    course_id: str
    preferences: Preferences = Field(default_factory=Preferences)
    evidence: tuple[Evidence, ...] = ()
    transcript: tuple[TranscriptTurn, ...] = ()
    summary: Summary | None = None
    objective_summaries: tuple[Summary, ...] = ()
