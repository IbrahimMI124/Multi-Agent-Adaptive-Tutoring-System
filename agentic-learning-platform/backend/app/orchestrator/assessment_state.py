"""Stored assessment state and result validation for the Curator."""

from typing import Literal

from pydantic import Field, model_validator

from ..agents.assessment.schemas import (
    Answer, Graded, Policy, PrepareRequest, Prepared, Purpose, Scope, has_deterministic_reasoning,
    missing_required_reasoning, prompt_fingerprint,
)
from ..contracts.common import Contract, Issue

POLICY_V1 = Policy(version="v1", rules=(
    "Cover every scoped mandatory objective with a required criterion and evaluate required reasoning.",
    "Classify explicit blanks as no_response. Missing required reasoning caps a correct judgment at partially_met.",
    "For required criteria, unscorable makes the objective inconclusive; all met is demonstrated; "
    "some met or partially met is partial; otherwise not_demonstrated.",
    "Any partial or not_demonstrated objective makes the attempt not_passed. "
    "Otherwise any inconclusive objective makes the attempt inconclusive. All demonstrated means passed.",
    "Use the saved grading snapshot. Verify outstanding objectives with fresh tasks and keep keys private.",
))
AttemptStatus = Literal["preparing", "open", "grading", "graded", "failed", "abandoned"]


class Series(Contract):
    id: str
    policy: Policy
    full_attempt_graded: bool = False
    demonstrated: tuple[str, ...] = ()


class Attempt(Contract):
    id: str
    session_id: str
    curriculum_version: int
    course_id: str
    scope: Scope
    status: AttemptStatus
    prepared: Prepared | None = None
    answers: tuple[Answer, ...] = ()
    result: Graded | None = None
    course_complete: bool = False
    review_objective_ids: tuple[str, ...] = ()
    issue: Issue | None = None


class ReportSelection(Contract):
    item_id: str = Field(min_length=1, pattern=r"\S")
    reason: str = Field(min_length=1, pattern=r"\S")


class AssessmentIssueReceipt(Contract):
    report_id: str
    attempt_id: str
    item_id: str
    status: Literal["pending_review"] = "pending_review"
    next_action: Literal["get_attempt"] = "get_attempt"


class StartSelection(Contract):
    purpose: Purpose = "course_completion"
    objective_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def check_scope_selection(self):
        if self.purpose == "targeted_check":
            if not self.objective_ids or len(set(self.objective_ids)) != len(self.objective_ids):
                raise ValueError("Supply a nonempty, unique objective scope for a targeted check")
        elif self.objective_ids:
            raise ValueError("The service determines completion and verification scope")
        return self


def valid_preparation(request: PrepareRequest, prepared: Prepared) -> bool:
    refs = request.references
    scope = request.payload.scope
    snapshot = prepared.snapshot
    if (
        (snapshot.attempt_id, snapshot.curriculum_version, snapshot.course_id)
        != (refs.attempt_id, refs.curriculum_version, refs.course_id)
        or snapshot.scope != scope or snapshot.policy != request.payload.policy
    ):
        return False
    public_text = " ".join((prepared.presentation.instructions, *(
        part for item in prepared.presentation.items for part in
        (item.id, item.prompt, item.format, item.instructions, *item.success_expectations)
    )))
    normalized_public = " ".join(public_text.casefold().split())
    if not prepared.presentation.instructions.strip() or any(
        len(key) >= 12 and key in normalized_public
        for key in (" ".join(item.reference_solution.casefold().split()) for item in snapshot.items)
    ):
        return False
    if missing_required_reasoning(request.payload.syllabus, snapshot) or has_deterministic_reasoning(snapshot):
        return False
    exclusions = request.payload.exclusions
    return all(
        all(value.strip() for value in (item.presentation.id, item.presentation.prompt,
                                         item.presentation.instructions, item.presentation.format))
        and
        item.presentation.id not in exclusions.item_or_exercise_ids
        and (item.presentation.reasoning_required or not item.requires_visible_reasoning)
        and prompt_fingerprint(item.presentation.prompt) not in exclusions.prompt_fingerprints
        and bool(item.reference_solution.strip())
        for item in snapshot.items
    )


def valid_grade(attempt: Attempt, grade: Graded) -> bool:
    assert attempt.prepared is not None
    snapshot = attempt.prepared.snapshot
    if (grade.scope != attempt.scope or grade.policy_version != snapshot.policy.version
            or not grade.reason.strip() or not grade.feedback.strip()):
        return False
    # Reject direct full-key disclosure in learner-facing feedback and evidence. This cannot
    # detect fragments or paraphrases and does not replace content review.
    public_text = " ".join((grade.feedback + " " + " ".join(entry.basis for entry in grade.objective_evidence)).casefold().split())
    for item in snapshot.items:
        reference = " ".join(item.reference_solution.casefold().split())
        if len(reference) >= 12 and reference in public_text:
            return False
    criteria = {c.id: (i.presentation, c) for i in snapshot.items for c in i.criteria}
    judged = {j.criterion_id: j for j in grade.judgments}
    if len(judged) != len(grade.judgments) or judged.keys() != criteria.keys():
        return False
    answers = {a.item_id: a for a in attempt.answers}
    required = {objective_id: [] for objective_id in attempt.scope.objective_ids}
    for cid, (item, criterion) in criteria.items():
        judgment = judged[cid]
        if not judgment.rationale.strip():
            return False
        if (judgment.item_id, judgment.objective_id, judgment.answer_ref) != (item.id, criterion.objective_id, item.id):
            return False
        answer = answers[item.id]
        if (judgment.outcome == "no_response") != (not answer.text.strip() and not answer.working.strip()):
            return False
        if (
            criterion.reasoning_required and judgment.outcome == "met"
            and (criterion.method == "deterministic"
                 or (criterion.method != "rubric" and not answer.working.strip()))
        ):
            return False
        if criterion.required:
            required[criterion.objective_id].append(judgment)

    evidence = {item.objective_id: item for item in grade.objective_evidence}
    if len(evidence) != len(grade.objective_evidence) or evidence.keys() != required.keys():
        return False
    for objective_id, judgments in required.items():
        entry = evidence[objective_id]
        outcomes = {j.outcome for j in judgments}
        item_ids = {j.item_id for j in judgments}
        expected_formats = {criteria[j.criterion_id][0].format for j in judgments}
        if "unscorable" in outcomes:
            status = "inconclusive"
        elif outcomes == {"met"}:
            status = "demonstrated"
        elif outcomes & {"met", "partially_met"}:
            status = "partial"
        else:
            status = "not_demonstrated"
        if (
            not entry.basis.strip() or entry.attempt_id != attempt.id or entry.status != status
            or set(entry.criterion_refs) != {j.criterion_id for j in judgments}
            or entry.item_count != len(item_ids) or set(entry.formats) != expected_formats
        ):
            return False

    statuses = {entry.status for entry in evidence.values()}
    outcome = "passed"
    if statuses & {"not_demonstrated", "partial"}:
        outcome = "not_passed"
    elif "inconclusive" in statuses:
        outcome = "inconclusive"
    return grade.outcome == outcome
