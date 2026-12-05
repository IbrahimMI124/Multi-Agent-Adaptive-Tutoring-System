from hashlib import sha256

from app.agents.assessment.schemas import (
    Criterion, CriterionJudgment, GradeResult, Graded, ObjectiveEvidence, PrepareResult,
    Prepared, Presentation, PrivateItem, PublicItem, GradingSnapshot,
)
from app.contracts.common import Issue

from . import envelope


class FixtureAssessment:
    """Synthetic tasks and scoring for offline integration. No production question bank."""

    def prepare_assessment(self, request):
        payload = request.payload
        refs = request.references
        variant = "verification" if payload.scope.purpose == "post_remediation_verification" else "initial"
        items = []
        for objective_id in payload.scope.objective_ids:
            item_id = f"{refs.attempt_id}:{objective_id}"
            prompt = (
                f"Explain {objective_id} for a file lookup."
                if variant == "verification" else f"Explain {objective_id} for a queue operation."
            )
            fingerprint = sha256(" ".join(prompt.lower().split()).encode()).hexdigest()
            if item_id in payload.exclusions.item_or_exercise_ids or fingerprint in payload.exclusions.prompt_fingerprints:
                return PrepareResult(**envelope(request), issue=Issue(
                    code="novelty_unmet", reason="Fixture has no unused prompt.", affected_refs=(objective_id,),
                ))
            items.append(PrivateItem(
                presentation=PublicItem(
                    id=item_id, prompt=prompt, format="short_answer", instructions="Explain your reasoning.",
                    reasoning_required=True, success_expectations=("Identify the relevant guarantee.",),
                ),
                criteria=(Criterion(
                    id=f"{item_id}:criterion", objective_id=objective_id, method="fixture",
                    required=True, reasoning_required=True, scoring_rules=("Match the synthetic fixture answer.",),
                ),),
                reference_solution="fixture answer",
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
            if not answer.text.strip():
                judgment, status = "no_response", "not_demonstrated"
            elif answer.text == "[unscorable fixture]":
                judgment, status = "unscorable", "inconclusive"
            elif answer.text != item.reference_solution:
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
            reason=f"Fixture scope outcome: {outcome}", judgments=tuple(judgments),
            objective_evidence=tuple(objective_evidence), feedback="Review objectives with missing evidence.",
        ))
