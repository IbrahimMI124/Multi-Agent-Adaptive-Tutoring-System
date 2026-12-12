"""Assessment boundary. Workers report judgments; the Curator decides clearance."""

from typing import Protocol

from .schemas import GradeRequest, GradeResult, PrepareRequest, PrepareResult


class AssessmentEngine(Protocol):
    def prepare_assessment(self, request: PrepareRequest) -> PrepareResult: ...
    def grade_submission(self, request: GradeRequest) -> GradeResult: ...
