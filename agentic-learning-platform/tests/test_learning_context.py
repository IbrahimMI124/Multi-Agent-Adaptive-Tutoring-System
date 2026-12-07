import pytest

from app.agents.learning_context.agent import (
    SUMMARY_CHARACTER_BUDGET, accept_summary, append_evidence, append_turn, refresh_summary, tutor_snapshot,
)
from app.agents.learning_context.schemas import SummaryProposal
from app.contracts.events import Evidence, TranscriptTurn


def test_snapshot_keeps_provenance_and_respects_objective_scope(context_record):
    context = context_record
    turn = TranscriptTurn(turn_id="t1", objective_id="spec_parts", learner_input="The caller.", reply="Try again.")
    practice = Evidence(
        id="b", kind="tutor_observation", origin_id="t1", curriculum_version=1, course_id=context.course_id,
        objective_id="spec_parts", status="answered_practice", basis="Needed a hint.", assistance="hinted",
    )
    grade = Evidence(
        id="c", kind="graded_assessment", origin_id="attempt", curriculum_version=1, course_id=context.course_id,
        objective_id="abstraction", status="demonstrated", basis="Met the saved criterion.",
    )
    context = append_turn(append_evidence(context, (grade,)), turn, (practice,))
    assert append_evidence(context, (grade,)) == context
    snapshot = tutor_snapshot(context, frozenset({"spec_parts"}))
    assert snapshot.evidence == (practice,)
    assert snapshot.recent_turns == (turn,)
    assert tutor_snapshot(context, frozenset({"abstraction"})).evidence == (grade,)


def test_late_summary_preserves_structured_evidence(context_record):
    context = context_record
    turn = TranscriptTurn(turn_id="t1", objective_id="spec_parts", learner_input="Start", reply="First example.")
    context = append_turn(context, turn, ())
    second = TranscriptTurn(turn_id="t2", objective_id="spec_parts", learner_input="Try it.", reply="Good practice.")
    evidence = Evidence(
        id="e", kind="tutor_observation", origin_id="t2", curriculum_version=1, course_id=context.course_id,
        objective_id="spec_parts", status="answered_practice", basis="Answered independently.", assistance="independent",
    )
    context = append_turn(context, second, (evidence,))
    proposal = SummaryProposal(session_id=context.session_id, base_revision=0, through_turn_id="t1", text="First example.")
    saved = accept_summary(context, proposal)
    assert saved.evidence == (evidence,)
    assert tutor_snapshot(saved, frozenset({"spec_parts"})).recent_turns == (second,)
    assert tutor_snapshot(saved, frozenset({"abstraction"})).summary is None
    with pytest.raises(ValueError, match="revision"):
        accept_summary(saved, proposal)


def test_corrected_self_report_remains_traceable(context_record):
    earlier = Evidence(
        id="report-1", kind="self_report", origin_id="familiarity-1", curriculum_version=1,
        course_id=context_record.course_id, objective_id="spec_parts", status="familiar", basis="Learner statement.",
    )
    correction = earlier.model_copy(update={
        "id": "report-2", "origin_id": "familiarity-2", "status": "unfamiliar",
        "basis": "Learner corrected the earlier statement.", "corrects_ids": ("report-1",),
    })
    record = append_evidence(context_record, (earlier, correction))
    assert record.evidence == (earlier, correction)
    assert tutor_snapshot(record, frozenset({"spec_parts"})).evidence == (correction,)


def test_context_budget_refresh_summarizes_only_the_selected_objective(context_record):
    first = TranscriptTurn(turn_id="1", objective_id="abstraction", learner_input="Private to this objective", reply="Example.")
    second = TranscriptTurn(turn_id="2", objective_id="spec_parts", learner_input="x" * SUMMARY_CHARACTER_BUDGET, reply="Reply.")
    third = TranscriptTurn(turn_id="3", objective_id="spec_parts", learner_input="Next question.", reply="Next reply.")
    updated = append_turn(append_turn(context_record, first, ()), second, ())
    refreshed = refresh_summary(updated, "spec_parts")
    summary, = refreshed.objective_summaries
    assert summary.through_turn_id == second.turn_id and "Private" not in summary.text
    after = append_turn(refreshed, third, ())
    scoped = tutor_snapshot(after, frozenset({"spec_parts"}))
    assert scoped.summary == summary and scoped.recent_turns == (third,)
    other = tutor_snapshot(after, frozenset({"abstraction"}))
    assert other.summary is None and other.recent_turns == (first,)
    with pytest.raises(ValueError, match="turn range"):
        accept_summary(after, SummaryProposal(
            session_id=after.session_id, base_revision=1, through_turn_id=first.turn_id,
            objective_id="spec_parts", text="Outside scope.",
        ))
