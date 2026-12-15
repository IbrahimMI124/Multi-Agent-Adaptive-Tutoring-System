"""Model-facing drafts and conversion to approved curriculum records."""

from typing import Annotated, Literal

from pydantic import Field

from ...contracts.common import Contract
from ...contracts.models import CurriculumProposal, Demonstration, Depth, Milestone, Outcome, Priority, SourceReference

Text = Annotated[str, Field(pattern=r"\S")]


class PreviewDirection(Contract):
    interpreted_direction: Text
    milestones: tuple[Text, ...] = Field(min_length=1)
    alternatives: tuple[Text, ...] = ()


class CoverageGap(Contract):
    coverage_gap: Text
    search_topics: tuple[Annotated[Text, Field(max_length=130)], ...] = Field(default=(), max_length=5)


class SourcedDraft(Contract):
    source_ids: tuple[Text, ...] = Field(min_length=1)


class TopicDraft(SourcedDraft):
    id: Text
    title: Text
    priority: Literal["mandatory", "recommended", "optional", "out_of_scope"]
    order: int | None = None


class ObjectiveDraft(SourcedDraft):
    id: Text
    topic_ids: tuple[Text, ...] = Field(min_length=1)
    outcome_ids: tuple[Text, ...] = Field(min_length=1)
    statement: Text
    depth: Depth
    priority: Priority
    demonstration: Demonstration


class CourseDraft(SourcedDraft):
    id: Text
    title: Text
    purpose: Text
    outcomes: tuple[Outcome, ...] = Field(min_length=1)
    topics: tuple[TopicDraft, ...] = Field(min_length=1)
    objectives: tuple[ObjectiveDraft, ...] = Field(min_length=1)


class PrerequisiteDraft(SourcedDraft):
    upstream_course_id: Text
    downstream_course_id: Text
    upstream_objective_ids: tuple[Text, ...] = Field(min_length=1)
    reason: Text
    academic_inference: bool


class RouteDraft(Contract):
    milestones: tuple[Milestone, ...] = Field(min_length=1)
    prerequisites: tuple[PrerequisiteDraft, ...] = ()
    courses: tuple[CourseDraft, ...] = Field(min_length=1)
    rationale: Text | None = None


def resolve_route(
    draft: RouteDraft, *, goal: str, direction: str, approved: dict[str, SourceReference],
    course_only: frozenset[str],
) -> CurriculumProposal:
    def resolve(record: SourcedDraft, *nested: str, topic_level_required: bool = False) -> dict:
        cited = set(record.source_ids)
        if not cited <= approved.keys():
            raise ValueError("Planner draft cites material outside the approved catalogue")
        if topic_level_required and not cited - course_only:
            raise ValueError("A topic or objective requires topic-level material")
        return {
            **record.model_dump(exclude={"source_ids", *nested}),
            "sources": tuple(approved[source_id] for source_id in dict.fromkeys(record.source_ids)),
        }

    courses = [
        {
            **resolve(course, "topics", "objectives"),
            "topics": [resolve(topic, topic_level_required=True) for topic in course.topics],
            "objectives": [
                dict(resolve(objective, topic_level_required=True), course_id=course.id)
                for objective in course.objectives
            ],
        }
        for course in draft.courses
    ]
    proposal = CurriculumProposal.model_validate({
        "goal": goal, "direction": direction, "milestones": draft.milestones, "courses": courses,
        "prerequisites": [resolve(edge) for edge in draft.prerequisites],
    })
    proposal.check_demonstration_requirements()
    pairs = {(edge.upstream_course_id, edge.downstream_course_id) for edge in proposal.prerequisites}
    if len(pairs) != len(proposal.prerequisites):
        raise ValueError("Planner draft repeats a prerequisite edge")
    required = {course_id for milestone in proposal.milestones for course_id in milestone.course_ids}
    upstream = {}
    for prerequisite, course in pairs:
        upstream.setdefault(course, []).append(prerequisite)
    outstanding = list(required)
    while outstanding:
        for prerequisite in upstream.get(outstanding.pop(), ()):
            if prerequisite not in required:
                required.add(prerequisite)
                outstanding.append(prerequisite)
    if required != {course.id for course in proposal.courses}:
        raise ValueError("Every course must support a milestone")
    return proposal
