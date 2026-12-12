"""Tutor boundary. A Tutor returns a report and does not write learner state."""

from typing import Protocol

from .schemas import TeachRequest, TeachResult


class Tutor(Protocol):
    def teach_turn(self, request: TeachRequest) -> TeachResult: ...
