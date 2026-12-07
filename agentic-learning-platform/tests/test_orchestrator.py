import pytest

from app.agents.tutor.schemas import LearnerInput, TeachResult
from app.contracts.common import Issue
from app.orchestrator.orchestrator import Orchestrator


def test_orchestrator_commits_tutor_observation_and_reuses_it(turn_store, tutor):
    service = Orchestrator(turn_store, tutor)
    start = service.teach_turn("learner-1", "session-1", "start", LearnerInput(kind="start"))
    answer = LearnerInput(kind="exercise_answer", exercise_id=start.output.pending_exercise.id, text="The caller.")
    practiced = service.teach_turn("learner-1", "session-1", "answer", answer)
    assert practiced.output.observations[0].assistance == "hinted"
    assert service.teach_turn("learner-1", "session-1", "answer", answer) == practiced
    assert len(tutor.requests) == 2

    followup = service.teach_turn("learner-1", "session-1", "next", LearnerInput(kind="message", text="What's next?"))
    context = tutor.requests[-1].payload.context
    saved, = context.evidence
    assert (saved.kind, saved.assistance, saved.origin_id) == ("tutor_observation", "hinted", practiced.references.turn_id)
    assert "independently" in followup.output.reply
    assert len(turn_store.sessions[("learner-1", "session-1")].context.evidence) == 1
    fresh = followup.output.pending_exercise
    assert fresh.id != answer.exercise_id and not fresh.assistance_history
    independent = service.teach_turn("learner-1", "session-1", "fresh-answer", LearnerInput(
        kind="exercise_answer", exercise_id=fresh.id, text="The divisor must be nonzero.",
    ))
    assert independent.output.observations[0].assistance == "independent"


def test_retry_reuses_frozen_request_and_rejects_wrong_result(turn_store, tutor):
    class UnreliableTutor:
        def __init__(self):
            self.requests = []

        def teach_turn(self, request):
            self.requests.append(request)
            if len(self.requests) == 1:
                return TeachResult(
                    request_id=request.request_id, action=request.action, references=request.references,
                    issue=Issue(code="unavailable", reason="Simulated outage", retryable=True),
                )
            if len(self.requests) == 2:
                received = tutor.teach_turn(request)
                return received.model_copy(update={"references": request.references.model_copy(update={"turn_id": "other"})})
            return tutor.teach_turn(request)

    worker = UnreliableTutor()
    service = Orchestrator(turn_store, worker)
    inputs = ("learner-1", "session-1", "same", LearnerInput(kind="start"))
    assert service.teach_turn(*inputs).issue.retryable
    assert service.teach_turn(*inputs).issue.code == "invalid_output"
    assert turn_store.sessions[("learner-1", "session-1")].context.transcript == ()
    assert service.teach_turn(*inputs).output is not None
    first, second, third = worker.requests
    assert first == second == third
    with pytest.raises(ValueError, match="reused"):
        service.teach_turn(*inputs[:3], LearnerInput(kind="message", text="Different input."))
    with pytest.raises(KeyError):
        service.teach_turn("other-learner", *inputs[1:])


def test_strategy_change_requires_distinct_difficulty_turns(turn_store, tutor):
    service = Orchestrator(turn_store, tutor)
    first = LearnerInput(kind="message", text="I'm stuck.")
    original = service.teach_turn("learner-1", "session-1", "stuck", first)
    assert service.teach_turn("learner-1", "session-1", "stuck", first) == original
    key = ("learner-1", "session-1")
    assert not turn_store.sessions[key].strategy_changes
    second = service.teach_turn("learner-1", "session-1", "still-stuck", LearnerInput(
        kind="message", text="I am still confused.",
    ))
    state = turn_store.sessions[key]
    change, = state.strategy_changes
    assert change.signal == "repeated_difficulty" and change.turn_id == second.references.turn_id
    assert state.strategy.id == "worked_example"
    service.teach_turn("learner-1", "session-1", "new-difficulty", first)
    assert turn_store.sessions[key].strategy_changes == state.strategy_changes


def test_unsupported_strategy_keeps_valid_teaching_reply(turn_store, tutor):
    class UnsupportedTutor:
        def teach_turn(self, request):
            report = tutor.teach_turn(request)
            advisory = report.output.recommended_next_action.model_copy(update={"strategy_id": "unregistered"})
            return report.model_copy(update={
                "output": report.output.model_copy(update={"recommended_next_action": advisory}),
            })

    service = Orchestrator(turn_store, UnsupportedTutor())
    result = service.teach_turn("learner-1", "session-1", "suggestion", LearnerInput(
        kind="message", text="Can you try a different approach?", different_approach=True,
    ))
    assert result.output is not None
    saved = turn_store.sessions[("learner-1", "session-1")]
    assert not saved.strategy_changes and len(saved.context.transcript) == 1
