"""Curriculum identities shared by Planner, Orchestrator, Tutor, and Assessment."""

from graphlib import CycleError, TopologicalSorter
from typing import Literal

from pydantic import Field, model_validator

from .common import Contract

Depth = Literal["recall", "explain", "apply", "analyze"]
Priority = Literal["mandatory", "recommended", "optional"]
ObjectiveStatus = Literal["demonstrated", "partial", "not_demonstrated", "inconclusive", "not_assessed"]


class SourceReference(Contract):
    source_id: str
    title: str
    institution: str
    url: str
    locator: str | None = None


class Outcome(Contract):
    id: str
    statement: str


class Topic(Contract):
    id: str
    title: str
    priority: Literal["mandatory", "recommended", "optional", "out_of_scope"]
    order: int | None = None
    sources: tuple[SourceReference, ...] = ()


class Demonstration(Contract):
    task_form: str
    reasoning_required: bool


class Objective(Contract):
    id: str
    course_id: str
    topic_ids: tuple[str, ...] = Field(min_length=1)
    outcome_ids: tuple[str, ...] = Field(min_length=1)
    statement: str
    depth: Depth
    priority: Priority
    demonstration: Demonstration
    sources: tuple[SourceReference, ...] = ()

    @property
    def requires_reasoning(self) -> bool:
        return self.demonstration.reasoning_required or self.depth in ("explain", "apply", "analyze")


class Course(Contract):
    id: str
    title: str
    purpose: str
    outcomes: tuple[Outcome, ...] = Field(min_length=1)
    sources: tuple[SourceReference, ...] = ()
    topics: tuple[Topic, ...] = Field(min_length=1)
    objectives: tuple[Objective, ...] = Field(min_length=1)

    @property
    def mandatory_ids(self) -> frozenset[str]:
        return frozenset(o.id for o in self.objectives if o.priority == "mandatory")


class Milestone(Contract):
    id: str
    description: str
    course_ids: tuple[str, ...] = Field(min_length=1)


class Prerequisite(Contract):
    upstream_course_id: str
    downstream_course_id: str
    upstream_objective_ids: tuple[str, ...] = Field(min_length=1)
    reason: str
    sources: tuple[SourceReference, ...] = ()
    academic_inference: bool = False


class CurriculumProposal(Contract):
    goal: str
    direction: str
    milestones: tuple[Milestone, ...] = Field(min_length=1)
    courses: tuple[Course, ...] = Field(min_length=1)
    prerequisites: tuple[Prerequisite, ...] = ()

    @model_validator(mode="after")
    def check_route(self):
        courses = {c.id: c for c in self.courses}
        groups = (
            [c.id for c in self.courses],
            [m.id for m in self.milestones],
            [o.id for c in self.courses for o in c.objectives],
            [t.id for c in self.courses for t in c.topics],
            [o.id for c in self.courses for o in c.outcomes],
        )
        if any(len(ids) != len(set(ids)) for ids in groups):
            raise ValueError("Record IDs must be unique within their type")
        for milestone in self.milestones:
            if not set(milestone.course_ids) <= courses.keys():
                raise ValueError("Milestone refers to an unknown course")
        for course in self.courses:
            topics = {t.id: t.priority for t in course.topics}
            outcomes = {o.id for o in course.outcomes}
            mandatory = [o for o in course.objectives if o.id in course.mandatory_ids]
            if not mandatory or any(
                o.course_id != course.id
                or not set(o.topic_ids) <= topics.keys()
                or not set(o.outcome_ids) <= outcomes
                or any(topics[t] == "out_of_scope" for t in o.topic_ids)
                for o in course.objectives
            ):
                raise ValueError("Invalid objective scope or missing mandatory objectives")
            if outcomes != {oid for o in mandatory for oid in o.outcome_ids}:
                raise ValueError("Mandatory objectives must cover every course outcome")
            if not {t for t, priority in topics.items() if priority == "mandatory"} <= {
                tid for o in mandatory for tid in o.topic_ids
            }:
                raise ValueError("Mandatory topics need mandatory objectives")
        graph = TopologicalSorter()
        for edge in self.prerequisites:
            upstream = courses.get(edge.upstream_course_id)
            if upstream is None or edge.downstream_course_id not in courses:
                raise ValueError("Prerequisite refers to an unknown course")
            if not set(edge.upstream_objective_ids) <= upstream.mandatory_ids:
                raise ValueError("Prerequisite must cite mandatory upstream objectives")
            graph.add(edge.downstream_course_id, edge.upstream_course_id)
        try:
            tuple(graph.static_order())
        except CycleError as exc:
            raise ValueError("Prerequisite graph must be acyclic") from exc
        return self

    def check_demonstration_requirements(self) -> None:
        if any(
            objective.requires_reasoning and not objective.demonstration.reasoning_required
            for course in self.courses for objective in course.objectives
        ):
            raise ValueError("Explanatory, applied, and analytical objectives must require reasoning")


class PublishedCurriculum(Contract):
    version: int = Field(ge=1)
    proposal: CurriculumProposal


class StudyRecommendation(Contract):
    course_id: str
    objective_ids: tuple[str, ...] = Field(min_length=1)
    action: Literal["study", "review", "skip_instruction"]
    reason: str
    evidence_refs: tuple[str, ...] = ()
