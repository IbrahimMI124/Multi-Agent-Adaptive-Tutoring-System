"""Shared worker envelope. Identity is resolved at the learner API boundary."""

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

Action = TypeVar("Action", bound=str)
Payload = TypeVar("Payload")


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class References(Contract):
    curriculum_version: int | None = Field(default=None, ge=1)
    preview_id: str | None = None
    course_id: str | None = None
    session_id: str | None = None
    turn_id: str | None = None
    attempt_id: str | None = None


class Issue(Contract):
    code: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    affected_refs: tuple[str, ...] = ()
    retryable: bool = False


class WorkerRequest(Contract, Generic[Action, Payload]):
    request_id: str = Field(min_length=1)
    action: Action
    references: References
    payload: Payload


class WorkerResult(Contract, Generic[Action, Payload]):
    request_id: str = Field(min_length=1)
    action: Action
    references: References
    output: Payload | None = None
    issue: Issue | None = None

    @model_validator(mode="after")
    def exactly_one_outcome(self):
        if (self.output is None) == (self.issue is None):
            raise ValueError("Return either output or an issue")
        return self

    def matches(self, request: WorkerRequest) -> bool:
        return (self.request_id, self.action, self.references) == (
            request.request_id, request.action, request.references
        )
