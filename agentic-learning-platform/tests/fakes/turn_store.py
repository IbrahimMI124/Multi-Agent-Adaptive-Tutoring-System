from dataclasses import dataclass

from app.agents.tutor.schemas import TeachRequest, TeachResult
from app.orchestrator.orchestrator import TeachingSession, TurnClaim


@dataclass
class Reservation:
    before: TeachingSession
    request: TeachRequest
    result: TeachResult | None = None


class MemoryTurnStore:
    """Single threaded repository double with ownership, reservations, replay, and stale writes."""

    def __init__(self, learner_id, session):
        self.sessions = {(learner_id, session.context.session_id): session}
        self.operations = {}

    def reserve_turn(self, learner_id, session_id, request_id, learner_input, build):
        key = (learner_id, request_id)
        session = self.sessions[(learner_id, session_id)]
        operation = self.operations.get(key)
        if operation is None:
            operation = Reservation(session, build(session))
            self.operations[key] = operation
        elif (
            operation.request.references.session_id != session_id
            or operation.request.payload.learner_input != learner_input
        ):
            raise ValueError("Request ID was reused with different input")
        return TurnClaim(operation.before, operation.request, operation.result)

    def finish_turn(self, learner_id, claim, result, updated=None):
        request = claim.request
        operation = self.operations[(learner_id, request.request_id)]
        if operation.result is not None:
            return operation.result
        if result.issue is not None and result.issue.retryable:
            return result
        key = (learner_id, request.references.session_id)
        if self.sessions[key] != claim.session:
            raise ValueError("Session changed while the Tutor was working")
        if updated is not None:
            self.sessions[key] = updated
        operation.result = result
        return result
