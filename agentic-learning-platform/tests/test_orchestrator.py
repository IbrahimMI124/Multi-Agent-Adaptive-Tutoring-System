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
