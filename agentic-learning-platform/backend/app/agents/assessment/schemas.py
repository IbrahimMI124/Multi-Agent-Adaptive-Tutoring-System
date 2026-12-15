from collections.abc import Iterable
from hashlib import sha256
from typing import Literal

from pydantic import Field, model_validator

from ...contracts.common import Contract, WorkerRequest, WorkerResult
from ...contracts.events import Evidence, Preferences
from ...contracts.models import Course, ObjectiveStatus, SourceReference

Purpose = Literal["course_completion", "targeted_check", "post_remediation_verification"]
Judgment = Literal["met", "partially_met", "not_met", "no_response", "unscorable"]


def prompt_fingerprint(prompt: str) -> str:
    return sha256(" ".join(prompt.lower().split()).encode()).hexdigest()


class Policy(Contract):
    version: str
    rules: tuple[str, ...] = Field(min_length=1)


class Scope(Contract):
    purpose: Purpose
    objective_ids: tuple[str, ...] = Field(min_length=1)
    completion_series_id: str | None = None

    @model_validator(mode="after")
    def check_scope(self):
        if len(set(self.objective_ids)) != len(self.objective_ids):
            raise ValueError("Assessment scope cannot repeat objectives")
        if (self.completion_series_id is None) != (self.purpose == "targeted_check"):
            raise ValueError("Only completion and verification use a completion series")
        return self


class Exclusions(Contract):
    item_or_exercise_ids: tuple[str, ...] = ()
    prompt_fingerprints: tuple[str, ...] = ()
    prior_prompts: tuple[str, ...] = ()
    scenario_fingerprints: tuple[str, ...] = ()
    value_fingerprints: tuple[str, ...] = ()
    answer_fingerprints: tuple[str, ...] = ()
    prior_prompts_by_objective: dict[str, tuple[str, ...]] | None = None

    def prompts_for(self, objective_ids: Iterable[str]) -> tuple[str, ...]:
        if self.prior_prompts_by_objective is None:
            return self.prior_prompts
        return tuple(dict.fromkeys(
            prompt for oid in objective_ids for prompt in self.prior_prompts_by_objective.get(oid, ())
        ))

    def excludes_prompt(self, prompt: str, objective_ids: Iterable[str]) -> bool:
        fingerprint = prompt_fingerprint(prompt)
        if self.prior_prompts_by_objective is None:
            return fingerprint in self.prompt_fingerprints
        return any(fingerprint == prompt_fingerprint(previous) for previous in self.prompts_for(objective_ids))


class SelectionContext(Contract):
    preferences: Preferences
    evidence: tuple[Evidence, ...] = ()
    strategy_ids: tuple[str, ...] = ()
    activity_formats: tuple[str, ...] = ()


class PrepareInput(Contract):
    scope: Scope
    syllabus: Course
    policy: Policy
    exclusions: Exclusions = Field(default_factory=Exclusions)
    selection: SelectionContext | None = None

    @model_validator(mode="after")
    def check_mandatory_scope(self):
        scoped = set(self.scope.objective_ids)
        if not scoped <= self.syllabus.mandatory_ids or (
            self.scope.purpose == "course_completion" and scoped != self.syllabus.mandatory_ids
        ):
            raise ValueError("Assessment scope does not match the mandatory objectives")
        return self


class PublicItem(Contract):
    id: str
    prompt: str
    format: str
    instructions: str
    reasoning_required: bool
    success_expectations: tuple[str, ...] = ()


class Presentation(Contract):
    instructions: str
    items: tuple[PublicItem, ...] = Field(min_length=1)


class Criterion(Contract):
    id: str
    objective_id: str
    method: str
    required: bool
    reasoning_required: bool
    scoring_rules: tuple[str, ...] = Field(min_length=1)
    # Optional zero-based indexes into this item’s public success expectations.
    public_expectation_indexes: tuple[int, ...] = ()


class PrivateItem(Contract):
    presentation: PublicItem
    criteria: tuple[Criterion, ...] = Field(min_length=1)
    reference_solution: str
    source_references: tuple[SourceReference, ...] = ()
    permitted_excerpts: tuple[str, ...] = ()

    @property
    def objective_ids(self) -> frozenset[str]:
        return frozenset(criterion.objective_id for criterion in self.criteria)

    @property
    def requires_visible_reasoning(self) -> bool:
        return any(criterion.required and criterion.reasoning_required for criterion in self.criteria)


class GradingSnapshot(Contract):
    attempt_id: str
    curriculum_version: int = Field(ge=1)
    course_id: str
    scope: Scope
    policy: Policy
    instruction_versions: tuple[str, ...]
    items: tuple[PrivateItem, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def coverage_and_ids(self):
        item_ids = [i.presentation.id for i in self.items]
        criteria = [c for i in self.items for c in i.criteria]
        criterion_ids = [c.id for c in criteria]
        scope = set(self.scope.objective_ids)
        for item in self.items:
            for criterion in item.criteria:
                indexes = criterion.public_expectation_indexes
                if len(indexes) != len(set(indexes)) or any(index < 0 or index >= len(item.presentation.success_expectations) for index in indexes):
                    raise ValueError("Invalid public expectation indexes")
        if len(item_ids) != len(set(item_ids)) or len(criterion_ids) != len(set(criterion_ids)):
            raise ValueError("Duplicate item or criterion IDs in grading snapshot")
        if not {c.objective_id for c in criteria} <= scope or {c.objective_id for c in criteria if c.required} != scope:
            raise ValueError("Every scoped objective needs a required criterion")
        return self


class Prepared(Contract):
    presentation: Presentation
    snapshot: GradingSnapshot

    @model_validator(mode="after")
    def check_public_items(self):
        if self.presentation.items != tuple(i.presentation for i in self.snapshot.items):
            raise ValueError("Presentation does not match the saved item order or content")
        return self


def missing_required_reasoning(syllabus: Course, snapshot: GradingSnapshot) -> tuple[str, ...]:
    needs_reasoning = {objective.id for objective in syllabus.objectives if objective.requires_reasoning}
    covered = {
        criterion.objective_id for item in snapshot.items for criterion in item.criteria
        if criterion.required and criterion.reasoning_required
    }
    missing = needs_reasoning - covered
    return tuple(oid for oid in snapshot.scope.objective_ids if oid in missing)


def has_deterministic_reasoning(snapshot: GradingSnapshot) -> bool:
    return any(
        criterion.method == "deterministic" and criterion.reasoning_required
        for item in snapshot.items for criterion in item.criteria
    )


class Answer(Contract):
    item_id: str
    text: str
    working: str = ""


class GradeInput(Contract):
    snapshot: GradingSnapshot
    answers: tuple[Answer, ...]
    # Render feedback using these after scoring the frozen answers.
    feedback_preferences: Preferences | None = None

    @model_validator(mode="after")
    def check_answers(self):
        item_ids = {i.presentation.id for i in self.snapshot.items}
        if item_ids != {a.item_id for a in self.answers} or len(item_ids) != len(self.answers):
            raise ValueError("Submit one answer or explicit blank for every saved item")
        return self


class CriterionJudgment(Contract):
    item_id: str
    criterion_id: str
    objective_id: str
    outcome: Judgment
    rationale: str
    answer_ref: str


class ObjectiveEvidence(Contract):
    objective_id: str
    attempt_id: str
    criterion_refs: tuple[str, ...]
    status: ObjectiveStatus
    basis: str
    item_count: int = Field(ge=0)
    formats: tuple[str, ...]


class Graded(Contract):
    scope: Scope
    policy_version: str
    outcome: Literal["passed", "not_passed", "inconclusive"]
    reason: str
    judgments: tuple[CriterionJudgment, ...]
    objective_evidence: tuple[ObjectiveEvidence, ...]
    feedback: str


PrepareRequest = WorkerRequest[Literal["prepare_assessment"], PrepareInput]
PrepareResult = WorkerResult[Literal["prepare_assessment"], Prepared]
GradeRequest = WorkerRequest[Literal["grade_submission"], GradeInput]
GradeResult = WorkerResult[Literal["grade_submission"], Graded]
