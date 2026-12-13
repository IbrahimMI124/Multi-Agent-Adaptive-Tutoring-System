"""Coordinate assessment lifecycle and apply eligible progression evidence."""

import json
import sqlite3
from uuid import uuid4

from ..agents.assessment.agent import AssessmentEngine
from ..agents.assessment.feedback import render_public_feedback
from ..agents.assessment.schemas import (
    Answer, Exclusions, GradeInput, GradeRequest, GradeResult, Graded, PrepareInput, PrepareRequest, PrepareResult, Scope,
    missing_required_reasoning, prompt_fingerprint,
)
from ..agents.learning_context.agent import append_evidence
from ..agents.planner.agent import Planner
from ..agents.planner.schemas import ReviewInput, ReviewRequest, ReviewResult
from ..agents.tutor.schemas import Remediation, TeachResult
from ..contracts.common import Issue, References
from ..contracts.events import Evidence
from ..contracts.models import Course, CurriculumProposal, StudyRecommendation
from ..db.assessment_repository import AssessmentRepository
from ..db.repositories import CurriculumIssue, Operation
from ..db.study_repository import StudyRepository, StudyUpdate
from .assessment_state import (
    AssessmentIssueReceipt, Attempt, POLICY_V1, ReportSelection, Series, StartSelection, valid_grade,
    valid_preparation,
)
from .orchestrator import TeachingSession


class AssessmentWorkflow:
    def __init__(self, repository: AssessmentRepository, engine: AssessmentEngine, planner: Planner | None = None):
        self.repository = repository
        self.operations = repository.operations
        self.engine = engine
        self.planner = planner

    def finish_study(
        self, learner_id: str, request_id: str, session_id: str, assignment_revision: int,
    ) -> TeachingSession:
        def confirm(db: sqlite3.Connection) -> str:
            state = self.repository.study(db, learner_id, session_id)
            version = state.context.curriculum_version
            StudyRepository._active_curriculum(db, learner_id, version)
            if state.familiarity_question is not None or StudyRepository.active_attempt(db, learner_id, version):
                return StudyUpdate(issue=Issue(
                    code="conflict", reason="Finish the pending familiarity check or assessment first",
                )).model_dump_json()
            if state.assignment_revision != assignment_revision:
                return StudyUpdate(issue=Issue(
                    code="conflict", reason="The assignment changed; resume before confirming it",
                )).model_dump_json()
            updated = state.model_copy(update={"ready_for_assessment": True, "advance_suggestion": None})
            self.repository.save_study(db, learner_id, updated)
            return StudyUpdate(session=updated).model_dump_json()

        def owned_session(db: sqlite3.Connection) -> str:
            state = self.repository.study(db, learner_id, session_id)
            StudyRepository._active_curriculum(db, learner_id, state.context.curriculum_version)
            return ""

        claim = self.operations.reserve(
            learner_id, request_id, "finish_study", json.dumps((session_id, assignment_revision)), owned_session,
        )
        saved = self.operations.apply(claim, confirm)
        assert saved is not None
        return StudyRepository.read_study_update(saved)

    def start(self, learner_id: str, request_id: str, session_id: str, selection: StartSelection) -> Attempt:
        def reserve(db: sqlite3.Connection) -> str:
            state = self.repository.study(db, learner_id, session_id)
            course = self._course(db, learner_id, state)
            version = state.context.curriculum_version
            if StudyRepository.active_attempt(db, learner_id, version):
                raise CurriculumIssue(Issue(code="conflict", reason="Resume the active assessment first"))
            if state.familiarity_question is not None:
                raise CurriculumIssue(Issue(code="conflict", reason="Finish the pending familiarity check first"))
            if state.course_complete:
                raise CurriculumIssue(Issue(code="conflict", reason="This course is already complete"))
            if selection.purpose != "targeted_check" and not (
                state.ready_for_assessment or not state.assignment
            ):
                raise CurriculumIssue(Issue(code="conflict", reason="Confirm the current study assignment first"))
            mandatory = tuple(o.id for o in course.objectives if o.priority == "mandatory")
            policy = POLICY_V1
            if selection.purpose == "targeted_check":
                assigned = {
                    objective_id
                    for recommendation in state.assignment
                    if recommendation.action != "skip_instruction"
                    for objective_id in recommendation.objective_ids
                }
                if not set(selection.objective_ids) <= assigned & course.mandatory_ids:
                    raise CurriculumIssue(Issue(code="invalid_reference", reason="Targeted check scope is unavailable"))
                scope = Scope(purpose=selection.purpose, objective_ids=selection.objective_ids)
            else:
                series = self.repository.series(db, learner_id, version, course.id) or Series(
                    id=str(uuid4()), policy=policy,
                )
                policy = series.policy
                if selection.purpose == "course_completion":
                    if series.full_attempt_graded:
                        raise CurriculumIssue(Issue(code="conflict", reason="Use scoped verification after review"))
                    objectives = mandatory
                else:
                    objectives = tuple(o for o in mandatory if o not in series.demonstrated)
                    if not series.full_attempt_graded or not objectives:
                        raise CurriculumIssue(Issue(code="conflict", reason="No outstanding verification is available"))
                scope = Scope(purpose=selection.purpose, objective_ids=objectives, completion_series_id=series.id)
                self.repository.save_series(db, learner_id, version, course.id, series)
            attempt = Attempt(
                id=str(uuid4()), session_id=session_id, curriculum_version=version, course_id=course.id,
                status="preparing", scope=scope,
            )
            exclusions = self._exclusions(db, learner_id, state, scope)
            self.repository.add(db, learner_id, attempt)
            return PrepareRequest(
                request_id=request_id, action="prepare_assessment", references=self._refs(attempt),
                payload=PrepareInput(scope=scope, syllabus=course, policy=policy, exclusions=exclusions),
            ).model_dump_json()

        claim = self.operations.reserve(
            learner_id, request_id, "start_assessment", json.dumps((session_id, selection.model_dump())), reserve,
        )
        if claim.result_json is not None:
            saved = Attempt.model_validate_json(claim.result_json)
            if saved.status == "open":
                current = self.repository.get(learner_id, saved.id)
                if current.issue is not None and current.issue.code == "superseded":
                    return current
            return saved
        return self._prepare(claim)

    def _prepare(self, claim: Operation) -> Attempt:
        learner_id = claim.learner_id
        request = PrepareRequest.model_validate_json(claim.worker_request_json)
        attempt_id = request.references.attempt_id
        assert attempt_id is not None
        try:
            report = PrepareResult.model_validate_json(self.engine.prepare_assessment(request).model_dump_json())
            issue, prepared = report.issue, report.output
            if not report.matches(request):
                issue = Issue(code="invalid_output", reason="Assessment preparation did not match the saved request.")
                prepared = None
            elif prepared is not None and not valid_preparation(request, prepared):
                issue = Issue(
                    code="invalid_output", reason="Assessment preparation returned an invalid draft. Retry this attempt.",
                    retryable=True,
                )
                prepared = None
        except TimeoutError:
            issue = Issue(code="unavailable", reason="Assessment preparation timed out; retry this request", retryable=True)
            prepared = None
        except (AttributeError, ValueError):
            issue = Issue(
                code="invalid_output", reason="Assessment preparation returned an invalid report. Retry this attempt.",
                retryable=True,
            )
            prepared = None

        def accept(db: sqlite3.Connection) -> str | None:
            attempt = self.repository.get_in(db, learner_id, attempt_id)
            if attempt.status != "preparing":
                return attempt.model_dump_json()
            StudyRepository._active_curriculum(db, learner_id, attempt.curriculum_version)
            updated = attempt.model_copy(update={
                "status": "preparing" if issue and issue.retryable else "failed" if issue else "open",
                "prepared": prepared, "issue": issue,
            })
            self.repository.save(db, learner_id, updated)
            return None if issue and issue.retryable else updated.model_dump_json()

        saved = self.operations.apply(claim, accept)
        return Attempt.model_validate_json(saved) if saved is not None else self.repository.get(learner_id, attempt_id)

    def submit(self, learner_id: str, request_id: str, attempt_id: str, answers: tuple[Answer, ...]) -> Attempt:
        # Item order in a submission does not change the answers it contains.
        answers = tuple(sorted(answers, key=lambda answer: answer.item_id))

        def freeze(db: sqlite3.Connection) -> str:
            attempt = self.repository.get_in(db, learner_id, attempt_id)
            StudyRepository._active_curriculum(db, learner_id, attempt.curriculum_version)
            if attempt.status != "open" or attempt.prepared is None:
                raise CurriculumIssue(Issue(code="conflict", reason="This assessment is not open for a new submission"))
            try:
                inputs = GradeInput(snapshot=attempt.prepared.snapshot, answers=answers)
            except ValueError as exc:
                raise CurriculumIssue(Issue(code="missing_input", reason="Submit one answer or explicit blank per item")) from exc
            self.repository.save(db, learner_id, attempt.model_copy(update={"status": "grading", "answers": answers}))
            return GradeRequest(
                request_id=request_id, action="grade_submission", references=self._refs(attempt), payload=inputs,
            ).model_dump_json()

        claim = self.operations.reserve(
            learner_id, request_id, "submit_assessment",
            json.dumps((attempt_id, [a.model_dump() for a in answers])), freeze,
        )
        if claim.result_json is not None:
            return Attempt.model_validate_json(claim.result_json)
        return self._grade(claim)

    def _grade(self, claim: Operation) -> Attempt:
        learner_id = claim.learner_id
        request = GradeRequest.model_validate_json(claim.worker_request_json)
        attempt_id = request.references.attempt_id
        assert attempt_id is not None
        attempt = self.repository.get(learner_id, attempt_id)
        curriculum = self.operations.get(learner_id, attempt.curriculum_version)
        syllabus = next(course for course in curriculum.proposal.courses if course.id == attempt.course_id)
        missing = missing_required_reasoning(syllabus, request.payload.snapshot)
        if missing:
            result = None
            issue = Issue(
                code="snapshot_invalid", reason="The saved assessment omitted required reasoning. Start a new attempt.",
                affected_refs=missing,
            )
        else:
            try:
                report = GradeResult.model_validate_json(self.engine.grade_submission(request).model_dump_json())
                if not report.matches(request) or (report.output is not None and not valid_grade(attempt, report.output)):
                    raise ValueError("Grade did not match the saved submission or policy")
                result, issue = report.output, report.issue
            except TimeoutError:
                result = None
                issue = Issue(code="unavailable", reason="Grading timed out; retry this submission", retryable=True)
            except (AttributeError, ValueError):
                result = None
                issue = Issue(code="invalid_output", reason="Assessment grading returned an invalid report")

        evidence = self._grade_evidence(attempt, result) if result is not None else ()
        review = self._recommend_review(learner_id, claim.request_id, attempt, evidence)

        def accept(db: sqlite3.Connection) -> str | None:
            current = self.repository.get_in(db, learner_id, attempt_id)
            if current.status != "grading":
                return current.model_dump_json()
            if issue is not None:
                updated = current.model_copy(update={"status": "grading" if issue.retryable else "failed", "issue": issue})
            else:
                assert result is not None
                updated = self._apply_grade(db, learner_id, current.model_copy(update={
                    "status": "graded", "result": result, "issue": None,
                }), evidence, review)
            self.repository.save(db, learner_id, updated)
            return None if issue and issue.retryable else updated.model_dump_json()

        saved = self.operations.apply(claim, accept)
        return Attempt.model_validate_json(saved) if saved is not None else self.repository.get(learner_id, attempt_id)

    def get(self, learner_id: str, attempt_id: str) -> Attempt:
        return self.repository.get(learner_id, attempt_id)

    def retry(self, learner_id: str, request_id: str, attempt_id: str) -> Attempt:
        def target(db: sqlite3.Connection) -> str:
            attempt = self.repository.get_in(db, learner_id, attempt_id)
            pending = self.repository.pending_operation(db, learner_id, attempt)
            return json.dumps((attempt.status, pending["request_id"] if pending is not None else None))

        saved = self.operations.record(learner_id, request_id, "retry_assessment", json.dumps(attempt_id), target)
        status, original_id = json.loads(saved)
        if original_id is not None:
            claim = self.operations.reclaim(learner_id, original_id)
            if claim is not None:
                if status == "preparing":
                    self._prepare(claim)
                else:
                    self._grade(claim)
        return self.get(learner_id, attempt_id)

    def abandon(self, learner_id: str, request_id: str, attempt_id: str) -> Attempt:
        def close(db: sqlite3.Connection) -> str:
            attempt = self.repository.get_in(db, learner_id, attempt_id)
            if attempt.status == "abandoned":
                return attempt.model_dump_json()
            if attempt.status not in ("preparing", "open"):
                raise CurriculumIssue(Issue(code="conflict", reason="Only an unsubmitted attempt can be abandoned"))
            state = self.repository.study(db, learner_id, attempt.session_id)
            if state.ready_for_assessment:
                self.repository.save_study(db, learner_id, state.model_copy(update={"ready_for_assessment": False}))
            return self.repository.abandon(db, learner_id, attempt).model_dump_json()

        saved = self.operations.record(
            learner_id, request_id, "abandon_assessment", json.dumps(attempt_id), close,
        )
        return Attempt.model_validate_json(saved)

    def report_issue(
        self, learner_id: str, request_id: str, attempt_id: str, selection: ReportSelection,
    ) -> AssessmentIssueReceipt:
        def save(db: sqlite3.Connection) -> str:
            attempt = self.repository.get_in(db, learner_id, attempt_id)
            if attempt.prepared is None or all(
                item.id != selection.item_id for item in attempt.prepared.presentation.items
            ):
                raise CurriculumIssue(Issue(code="invalid_reference", reason="Assessment item is unavailable"))
            receipt = AssessmentIssueReceipt(report_id=str(uuid4()), attempt_id=attempt_id, item_id=selection.item_id)
            self.repository.save_issue(db, learner_id, receipt, selection.reason, self.operations.clock())
            return receipt.model_dump_json()

        saved = self.operations.record(
            learner_id, request_id, "report_assessment_issue", json.dumps((attempt_id, selection.model_dump())), save,
        )
        return AssessmentIssueReceipt.model_validate_json(saved)

    @staticmethod
    def _refs(attempt: Attempt) -> References:
        return References(curriculum_version=attempt.curriculum_version, course_id=attempt.course_id,
                          session_id=attempt.session_id, attempt_id=attempt.id)

    @staticmethod
    def _course(db: sqlite3.Connection, learner_id: str, state: TeachingSession, *, active: bool = True) -> Course:
        if active:
            row = StudyRepository._active_curriculum(db, learner_id, state.context.curriculum_version)
        else:
            row = db.execute(
                "SELECT proposal_json FROM curricula WHERE learner_id = ? AND version = ?",
                (learner_id, state.context.curriculum_version),
            ).fetchone()
        assert row is not None
        proposal = CurriculumProposal.model_validate_json(row["proposal_json"])
        return next(c for c in proposal.courses if c.id == state.context.course_id)

    def _exclusions(self, db: sqlite3.Connection, learner_id: str, state: TeachingSession, scope: Scope) -> Exclusions:
        version, course = state.context.curriculum_version, state.context.course_id
        objective_ids = set(scope.objective_ids)
        items = [(item.presentation.id, item.presentation.prompt, item.objective_ids & objective_ids)
                 for past in self.repository.history(db, learner_id, version, course)
                 if past.prepared is not None for item in past.prepared.snapshot.items
                 if item.objective_ids & objective_ids]
        # Previous accepted turns retain the prompts even after an exercise is answered.
        rows = db.execute(
            "SELECT result_json FROM curriculum_operations WHERE learner_id = ? AND action = 'teach_turn' "
            "AND result_json IS NOT NULL", (learner_id,),
        )
        for row in rows:
            turn = TeachResult.model_validate_json(row["result_json"])
            if (turn.references.curriculum_version, turn.references.course_id) == (version, course):
                if (turn.output is not None and turn.output.pending_exercise is not None
                        and turn.output.pending_exercise.objective_id in objective_ids):
                    exercise = turn.output.pending_exercise
                    items.append((exercise.id, exercise.prompt, frozenset({exercise.objective_id})))
        prompts_by_objective: dict[str, list[str]] = {oid: [] for oid in scope.objective_ids}
        for _, prompt, assessed_objectives in items:
            for oid in assessed_objectives:
                prompts_by_objective[oid].append(prompt)
        return Exclusions(
            item_or_exercise_ids=tuple(dict.fromkeys(item_id for item_id, _, _ in items)),
            prompt_fingerprints=tuple(dict.fromkeys(prompt_fingerprint(prompt) for _, prompt, _ in items)),
            prior_prompts=tuple(dict.fromkeys(prompt for _, prompt, _ in items)),
            prior_prompts_by_objective={
                oid: tuple(dict.fromkeys(prompts)) for oid, prompts in prompts_by_objective.items()
            },
        )

    @staticmethod
    def _grade_evidence(attempt: Attempt, grade: Graded) -> tuple[Evidence, ...]:
        return tuple(Evidence(
            id=f"{attempt.id}:{entry.objective_id}", kind="graded_assessment", origin_id=attempt.id,
            curriculum_version=attempt.curriculum_version, course_id=attempt.course_id,
            objective_id=entry.objective_id, status=entry.status, basis=entry.basis,
        ) for entry in grade.objective_evidence)

    def _recommend_review(
        self, learner_id: str, request_id: str, attempt: Attempt, evidence: tuple[Evidence, ...],
    ) -> dict[str, StudyRecommendation]:
        if self.planner is None or attempt.scope.purpose == "targeted_check":
            return {}
        gaps = {e.id: e.objective_id for e in evidence if e.status in ("partial", "not_demonstrated", "inconclusive")}
        if not gaps:
            return {}
        with self.operations.database.transaction() as db:
            row = self.operations._curriculum_row(db, learner_id, attempt.curriculum_version)
            if not row["active"]:
                return {}
            curriculum = self.operations._published(row)
            state = self.repository.study(db, learner_id, attempt.session_id)
        request = ReviewRequest(
            request_id=request_id, action="recommend_review", references=self._refs(attempt),
            payload=ReviewInput(
                curriculum=curriculum, course_id=attempt.course_id, evidence=evidence, assignment=state.assignment,
            ),
        )
        try:
            raw = self.planner.recommend_review(request)
            if not isinstance(raw, ReviewResult):
                return {}
            report = ReviewResult.model_validate_json(raw.model_dump_json())
        except (TimeoutError, ValueError):
            return {}
        if not report.matches(request) or report.output is None:
            return {}
        accepted = {}
        for item in report.output.recommendations:
            ids = set(item.objective_ids)
            if (
                item.action != "review" or item.course_id != attempt.course_id or not item.reason.strip()
                or len(ids) != len(item.objective_ids) or ids.intersection(accepted)
                or any(ref not in gaps for ref in item.evidence_refs)
                or {gaps[ref] for ref in item.evidence_refs} != ids
            ):
                return {}
            for objective in item.objective_ids:
                refs = tuple(ref for ref in item.evidence_refs if gaps[ref] == objective)
                accepted[objective] = item.model_copy(update={"objective_ids": (objective,), "evidence_refs": refs})
        return accepted

    def _apply_grade(
        self, db: sqlite3.Connection, learner_id: str, attempt: Attempt,
        evidence: tuple[Evidence, ...], review: dict[str, StudyRecommendation],
    ) -> Attempt:
        grade = attempt.result
        assert grade is not None
        state = self.repository.study(db, learner_id, attempt.session_id)
        state = state.model_copy(update={"context": append_evidence(state.context, evidence)})
        if attempt.scope.purpose == "targeted_check":
            self.repository.save_study(db, learner_id, state)
            return attempt

        version, course_id = attempt.curriculum_version, attempt.course_id
        series = self.repository.series(db, learner_id, version, course_id)
        assert series is not None and series.id == attempt.scope.completion_series_id
        course = self._course(db, learner_id, state, active=False)
        demonstrated = set(series.demonstrated)
        demonstrated.update(e.objective_id for e in grade.objective_evidence if e.status == "demonstrated")
        outstanding = tuple(o for o in course.objectives if o.id in course.mandatory_ids - demonstrated)
        self.repository.save_series(db, learner_id, version, course_id, series.model_copy(update={
            "full_attempt_graded": True, "demonstrated": tuple(sorted(demonstrated)),
        }))
        updates = dict(
            ready_for_assessment=False, pending_exercise=None, pending_exercise_fresh=False, advance_suggestion=None,
        )
        if outstanding:
            ids = tuple(o.id for o in outstanding)
            fallback = StudyRecommendation(
                course_id=course_id, objective_ids=ids, action="review", reason="Review the objectives still outstanding.",
            )
            assignment = (fallback,)
            if review.keys() & set(ids) and self.operations._curriculum_row(db, learner_id, version)["active"]:
                assignment = tuple(
                    review[objective] if objective in review else fallback.model_copy(update={"objective_ids": (objective,)})
                    for objective in ids
                )
            updates.update(
                objective=outstanding[0], assignment=assignment,
                assignment_revision=state.assignment_revision + 1,
                remediation=Remediation(missed_objective_ids=ids, feedback=grade.feedback),
                remediation_feedback_by_objective={
                    objective_id: (_single_objective_public_feedback(attempt, grade, objective_id)
                                   if len(ids) == 1 else _scoped_review_feedback(attempt, grade, objective_id))
                    for objective_id in ids
                },
            )
            attempt = attempt.model_copy(update={"review_objective_ids": ids})
        else:
            self.repository.complete(db, learner_id, version, course_id)
            updates.update(course_complete=True, remediation=None, remediation_feedback_by_objective={})
            attempt = attempt.model_copy(update={"course_complete": True})
        self.repository.save_study(db, learner_id, state.model_copy(update=updates))
        return attempt


def _scoped_review_feedback(attempt: Attempt, grade, objective_id: str) -> str:
    """Build current-objective guidance from public expectations and fixed evidence."""
    assert attempt.prepared is not None
    evidence = next((entry for entry in grade.objective_evidence if entry.objective_id == objective_id), None)
    status = evidence.status if evidence is not None else "inconclusive"
    parts = [f"Assessment result for {objective_id}: {status}. Review this objective and try a fresh practice task."]
    for item in attempt.prepared.snapshot.items:
        relevant = [criterion for criterion in item.criteria if criterion.required and criterion.objective_id == objective_id]
        if not relevant:
            continue
        if all(criterion.public_expectation_indexes for criterion in relevant):
            indexes = sorted({index for criterion in relevant for index in criterion.public_expectation_indexes})
            selected = (item.presentation.success_expectations[index] for index in indexes)
        elif all(criterion.objective_id == objective_id for criterion in item.criteria):
            selected = iter(item.presentation.success_expectations)
        else:
            # An unmapped shared item cannot safely attribute its expectations.
            selected = iter(())
        expectations = [text.strip() for text in selected if text.strip()]
        if expectations:
            rendered = " ".join(text if text.endswith((".", "?", "!")) else text + "." for text in expectations)
            parts.append(f"Question {item.presentation.id}: {rendered}")
    return " ".join(parts)


def _single_objective_public_feedback(attempt: Attempt, grade, objective_id: str) -> str:
    """Keep the original feedback only when its scope is mechanically verifiable."""
    assert attempt.prepared is not None
    snapshot = attempt.prepared.snapshot
    unresolved = {judgment.objective_id for judgment in grade.judgments if judgment.outcome != "met"}
    shared = any(len({criterion.objective_id for criterion in item.criteria}) > 1 for item in snapshot.items)
    canonical = render_public_feedback(snapshot, grade.judgments, grade.outcome)
    if not shared and unresolved == {objective_id} and grade.feedback == canonical:
        return grade.feedback
    return _scoped_review_feedback(attempt, grade, objective_id)
