from typing import Literal

from pydantic import Field

from ...contracts.common import Contract, WorkerRequest, WorkerResult
from ...contracts.events import Evidence
from ...contracts.models import CurriculumProposal, PublishedCurriculum, SourceReference, StudyRecommendation


class GoalInput(Contract):
    goal: str
    clarifications: tuple[str, ...] = ()


class GoalPreview(Contract):
    goal: str
    interpreted_direction: str
    milestones: tuple[str, ...] = Field(min_length=1)
    alternatives: tuple[str, ...] = ()


class Clarification(Contract):
    question: str


class BuildInput(Contract):
    preview: GoalPreview
    selected_direction: str
    approved_sources: tuple[SourceReference, ...] = ()


class FamiliarityQuestion(Contract):
    id: str
    prompt: str
    objective_ids: tuple[str, ...] = Field(min_length=1)


class FamiliarityAnswer(Contract):
    question_id: str
    answer: str


class FamiliarityInput(Contract):
    curriculum: PublishedCurriculum
    course_id: str
    evidence: tuple[Evidence, ...] = ()
    answer: FamiliarityAnswer | None = None
    remaining_prompt_budget: int = Field(ge=0, le=2)
    question: FamiliarityQuestion | None = None


class Recommendations(Contract):
    recommendations: tuple[StudyRecommendation, ...] = ()


class ReviewInput(Contract):
    curriculum: PublishedCurriculum
    course_id: str
    evidence: tuple[Evidence, ...]
    assignment: tuple[StudyRecommendation, ...]


class ReplanInput(Contract):
    curriculum: PublishedCurriculum
    reason: str
    updated_preview: GoalPreview | None = None
    approved_sources: tuple[SourceReference, ...] = ()


class ReplanProposal(Contract):
    proposal: CurriculumProposal
    rationale: str


PreviewRequest = WorkerRequest[Literal["preview_goal"], GoalInput]
PreviewResult = WorkerResult[Literal["preview_goal"], GoalPreview | Clarification]
BuildRequest = WorkerRequest[Literal["build_curriculum"], BuildInput]
BuildResult = WorkerResult[Literal["build_curriculum"], CurriculumProposal]
FamiliarityRequest = WorkerRequest[Literal["check_familiarity"], FamiliarityInput]
FamiliarityResult = WorkerResult[Literal["check_familiarity"], FamiliarityQuestion | Recommendations]
ReviewRequest = WorkerRequest[Literal["recommend_review"], ReviewInput]
ReviewResult = WorkerResult[Literal["recommend_review"], Recommendations]
ReplanRequest = WorkerRequest[Literal["replan_curriculum"], ReplanInput]
ReplanResult = WorkerResult[Literal["replan_curriculum"], ReplanProposal]
