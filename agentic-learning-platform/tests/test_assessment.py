import pytest
from pydantic import ValidationError

from app.agents.assessment.schemas import (
    Answer, GradeInput, GradeRequest, GradingSnapshot, Policy, PrepareInput, PrepareRequest, Scope,
)
from app.contracts.common import References
from app.contracts.events import Preferences

from .component_fixtures import CONTRACTS

POLICY = Policy(version="fixture-v1", rules=("See the v1 assessment rules in docs/REQUIREMENTS.md.",))


def prepare(assessment, purpose="course_completion", objective_ids=("spec_parts", "abstraction"), attempt_id="a1"):
    request = PrepareRequest(
        request_id=f"prepare-{attempt_id}", action="prepare_assessment",
        references=References(curriculum_version=1, course_id=CONTRACTS.id, attempt_id=attempt_id),
        payload=PrepareInput(
            scope=Scope(purpose=purpose, objective_ids=objective_ids, completion_series_id="series-1"),
            syllabus=CONTRACTS, policy=POLICY,
        ),
    )
    report = assessment.prepare_assessment(request)
    assert report.matches(request)
    return request.references, report.output


def test_snapshot_is_separate_and_grades_offline(assessment):
    refs, prepared = prepare(assessment)
    public = prepared.presentation.model_dump_json()
    assert "fixture answer" not in public and "scoring_rules" not in public
    snapshot = GradingSnapshot.model_validate_json(prepared.snapshot.model_dump_json())
    answers = (
        Answer(item_id=snapshot.items[0].presentation.id, text=""),
        Answer(item_id=snapshot.items[1].presentation.id, text="[unscorable fixture]"),
    )
    request = GradeRequest(request_id="grade-1", action="grade_submission", references=refs,
                           payload=GradeInput(snapshot=snapshot, answers=answers))
    report = assessment.grade_submission(request)
    assert report.matches(request)
    assert report.output.outcome == "not_passed"
    assert [j.outcome for j in report.output.judgments] == ["no_response", "unscorable"]
    with_preferences = request.model_copy(update={
        "payload": request.payload.model_copy(update={"feedback_preferences": Preferences(language="en")}),
    })
    assert assessment.grade_submission(with_preferences).output.judgments == report.output.judgments


def test_verification_is_fresh_scoped_and_checks_reasoning(assessment):
    _, initial = prepare(assessment)
    refs, verification = prepare(assessment, "post_remediation_verification", ("abstraction",), "a2")
    item, = verification.presentation.items
    assert item.prompt != initial.presentation.items[1].prompt
    assert verification.snapshot.scope.completion_series_id == initial.snapshot.scope.completion_series_id
    request = GradeRequest(
        request_id="grade-2", action="grade_submission", references=refs,
        payload=GradeInput(snapshot=verification.snapshot, answers=(Answer(item_id=item.id, text="fixture answer"),)),
    )
    grade = assessment.grade_submission(request).output
    assert grade.outcome == "not_passed"
    assert grade.objective_evidence[0].status == "partial"
    assert grade.judgments[0].outcome == "partially_met"


def test_reject_missing_required_criterion_and_omitted_answer(assessment):
    _, prepared = prepare(assessment)
    invalid = prepared.snapshot.model_dump()
    invalid["items"][0]["criteria"][0]["required"] = False
    with pytest.raises(ValidationError, match="required criterion"):
        GradingSnapshot.model_validate(invalid)
    with pytest.raises(ValidationError, match="explicit blank"):
        GradeInput(snapshot=prepared.snapshot, answers=())
