"""Deterministic assessment adapter for local integration only."""

from .schemas import (
    Criterion, CriterionJudgment, GradeResult, Graded, ObjectiveEvidence, PrepareResult,
    Prepared, Presentation, PrivateItem, PublicItem, GradingSnapshot, prompt_fingerprint,
)
from ...contracts.common import Issue

def envelope(request):
    return dict(request_id=request.request_id, action=request.action, references=request.references)


PROMPTS = {
    "spec_parts": (
        "For a queue pop, who ensures the queue is nonempty, and what does the function guarantee?",
        "For a file lookup, distinguish the caller's precondition from the function's postcondition.",
        "For a division function, identify the caller's obligation and the function's guarantee.",
    ),
    "abstraction": (
        "If a queue switches its internal representation, what can callers still rely on and why?",
        "A map changes from a list to a hash table. What behavior can callers rely on, and why?",
        "A list changes how it stores elements. Explain the boundary between its contract and its implementation.",
    ),
    "justify_choice": (
        "Compare two cache designs and justify a trade-off involving latency.",
        "Compare two queue designs and justify an availability trade-off.",
        "Compare centralized and replicated storage using a quality attribute.",
    ),
}

SOLUTIONS = {
    "spec_parts": "The caller satisfies the precondition; the function guarantees the postcondition.",
    "abstraction": "The interface contract guarantees observable behavior while hiding implementation details.",
    "justify_choice": "A trade-off compares latency or availability to the cost or complexity of alternatives.",
}

TERMS = {
    "spec_parts": (("caller",), ("precondition", "nonempty", "non-empty", "nonzero"), ("guarantee", "postcondition")),
    "abstraction": (("contract", "interface"), ("behavior", "behaviour", "guarantee"), ("implementation", "detail", "internal")),
    "justify_choice": (("trade",), ("latency", "availability", "reliability"), ("cost", "complex", "overhead")),
}


class WorkbenchAssessment:
    """Synthetic tasks and scoring for offline integration. No production question bank."""

    def prompts(self, objective_id):
        return PROMPTS.get(objective_id, (f"Explain {objective_id} with a concrete example.",))

    def solution(self, objective_id):
        return SOLUTIONS.get(objective_id, "Give the required explanation and justify it.")

    def matches(self, objective_id, answer, reference):
        groups = TERMS.get(objective_id)
        if groups is None:
            return answer.casefold() == reference.casefold()
        text = answer.casefold()
        return all(any(term in text for term in group) for group in groups)

    def prepare_assessment(self, request):
        payload = request.payload
        refs = request.references
        items = []
        for objective_id in payload.scope.objective_ids:
            item_id = f"{refs.attempt_id}:{objective_id}"
            candidates = self.prompts(objective_id)
            if payload.scope.purpose == "post_remediation_verification":
                candidates = (*candidates[1:], candidates[0])
            prompt = next((p for p in candidates if prompt_fingerprint(p) not in payload.exclusions.prompt_fingerprints), None)
            if item_id in payload.exclusions.item_or_exercise_ids or prompt is None:
                return PrepareResult(**envelope(request), issue=Issue(
                    code="novelty_unmet", reason="Workbench has no unused prompt.", affected_refs=(objective_id,),
                ))
            objective = next(o for o in payload.syllabus.objectives if o.id == objective_id)
            items.append(PrivateItem(
                presentation=PublicItem(
                    id=item_id, prompt=prompt, format="short_answer", instructions="Explain your reasoning.",
                    reasoning_required=True, success_expectations=("Identify the relevant guarantee.",),
                ),
                criteria=(Criterion(
                    id=f"{item_id}:criterion", objective_id=objective_id, method="fixture",
                    required=True, reasoning_required=True, scoring_rules=("Assess the concepts listed for the workbench objective.",),
                ),),
                reference_solution=self.solution(objective_id), source_references=objective.sources,
            ))
        snapshot = GradingSnapshot(
            attempt_id=refs.attempt_id, curriculum_version=refs.curriculum_version, course_id=refs.course_id,
            scope=payload.scope, policy=payload.policy, instruction_versions=("fixture-v1",), items=tuple(items),
        )
        return PrepareResult(**envelope(request), output=Prepared(
            presentation=Presentation(instructions="Answer each question.", items=tuple(i.presentation for i in items)),
            snapshot=snapshot,
        ))

    def grade_submission(self, request):
        snapshot = request.payload.snapshot
        if (
            request.references.attempt_id, request.references.curriculum_version, request.references.course_id
        ) != (snapshot.attempt_id, snapshot.curriculum_version, snapshot.course_id):
            return GradeResult(**envelope(request), issue=Issue(
                code="snapshot_invalid", reason="Request did not reference the saved fixture attempt.",
            ))
        answers = {a.item_id: a for a in request.payload.answers}
        judgments = []
        objective_evidence = []
        for item in snapshot.items:
            criterion = item.criteria[0]  # The fixture uses one required criterion per objective.
            answer = answers[item.presentation.id]
            if not answer.text.strip() and not answer.working.strip():
                judgment, status = "no_response", "not_demonstrated"
            elif answer.text == "[unscorable fixture]":
                judgment, status = "unscorable", "inconclusive"
            elif not self.matches(criterion.objective_id, answer.text, item.reference_solution):
                judgment, status = "not_met", "not_demonstrated"
            elif not answer.working.strip():
                judgment, status = "partially_met", "partial"
            else:
                judgment, status = "met", "demonstrated"
            judgments.append(CriterionJudgment(
                item_id=answer.item_id, criterion_id=criterion.id, objective_id=criterion.objective_id,
                outcome=judgment, rationale=f"Fixture judgment: {judgment}", answer_ref=answer.item_id,
            ))
            objective_evidence.append(ObjectiveEvidence(
                objective_id=criterion.objective_id, attempt_id=snapshot.attempt_id,
                criterion_refs=(criterion.id,), status=status, basis=f"One fixture item: {status}",
                item_count=1, formats=(item.presentation.format,),
            ))
        statuses = {entry.status for entry in objective_evidence}
        if statuses & {"partial", "not_demonstrated"}:
            outcome = "not_passed"
        elif "inconclusive" in statuses:
            outcome = "inconclusive"
        else:
            outcome = "passed"
        return GradeResult(**envelope(request), output=Graded(
            scope=snapshot.scope, policy_version=snapshot.policy.version, outcome=outcome,
            reason=f"Workbench scope outcome: {outcome}", judgments=tuple(judgments),
            objective_evidence=tuple(objective_evidence), feedback=(
                "All objectives in this attempt were demonstrated."
                if outcome == "passed" else "Review " + ", ".join(
                    e.objective_id for e in objective_evidence if e.status != "demonstrated"
                ) + ". Explain your reasoning in the verification task."
            ),
        ))
