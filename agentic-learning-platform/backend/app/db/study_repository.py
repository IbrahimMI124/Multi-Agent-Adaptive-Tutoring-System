"""Durable course sessions and Tutor turns under the Orchestrator's ownership."""

import json
import sqlite3
from collections.abc import Callable

from ..agents.tutor.schemas import LearnerInput, TeachRequest, TeachResult
from ..contracts.common import Contract, Issue
from ..contracts.models import CurriculumProposal, PublishedCurriculum
from ..orchestrator.orchestrator import TeachingSession, TurnClaim
from .repositories import CurriculumIssue, CurriculumRepository, Operation


class FrozenTurn(Contract):
    session: TeachingSession
    request: TeachRequest


class StudyRepository:
    def __init__(self, operations: CurriculumRepository):
        self.operations = operations

    @staticmethod
    def _active_curriculum(db: sqlite3.Connection, learner_id: str, version: int) -> sqlite3.Row:
        row = db.execute(
            "SELECT proposal_json, active FROM curricula WHERE learner_id = ? AND version = ?",
            (learner_id, version),
        ).fetchone()
        if row is None:
            raise CurriculumIssue(Issue(code="invalid_reference", reason="Curriculum is unavailable"))
        if not row["active"]:
            raise CurriculumIssue(Issue(code="conflict", reason="Use the active curriculum for study"))
        return row

    @staticmethod
    def _get_session(db: sqlite3.Connection, learner_id: str, session_id: str) -> TeachingSession:
        row = db.execute(
            "SELECT session_json FROM study_sessions WHERE learner_id = ? AND session_id = ?",
            (learner_id, session_id),
        ).fetchone()
        if row is None:
            raise CurriculumIssue(Issue(code="invalid_reference", reason="Study session is unavailable"))
        return TeachingSession.model_validate_json(row["session_json"])

    def open(
        self, learner_id: str, request_id: str, version: int, course_id: str,
        build: Callable[[PublishedCurriculum], TeachingSession],
    ) -> TeachingSession:
        def new_session(db: sqlite3.Connection) -> str:
            row = self._active_curriculum(db, learner_id, version)
            curriculum = PublishedCurriculum(
                version=version, proposal=CurriculumProposal.model_validate_json(row["proposal_json"]),
            )
            return build(curriculum).model_dump_json()

        claim = self.operations.reserve(
            learner_id, request_id, "open_course", json.dumps((version, course_id)), new_session,
        )
        if claim.result_json is not None:
            return TeachingSession.model_validate_json(claim.result_json)

        def insert_or_read(db: sqlite3.Connection) -> str:
            self._active_curriculum(db, learner_id, version)
            saved = db.execute(
                "SELECT session_json FROM study_sessions WHERE learner_id = ? AND version = ? AND course_id = ?",
                (learner_id, version, course_id),
            ).fetchone()
            if saved is not None:
                return saved["session_json"]
            proposed = TeachingSession.model_validate_json(claim.worker_request_json)
            db.execute(
                "INSERT INTO study_sessions (learner_id, session_id, version, course_id, session_json) "
                "VALUES (?, ?, ?, ?, ?)",
                (learner_id, proposed.context.session_id, version, course_id, claim.worker_request_json),
            )
            return claim.worker_request_json

        result = self.operations.apply(claim, insert_or_read)
        assert result is not None
        return TeachingSession.model_validate_json(result)

    def resume(self, learner_id: str, session_id: str) -> TeachingSession:
        with self.operations.database.transaction() as db:
            return self._get_session(db, learner_id, session_id)

    def reserve_turn(
        self, learner_id: str, session_id: str, request_id: str, learner_input: LearnerInput,
        build: Callable[[TeachingSession], TeachRequest],
    ) -> TurnClaim:
        def new_request(db: sqlite3.Connection) -> str:
            session = self._get_session(db, learner_id, session_id)
            self._active_curriculum(db, learner_id, session.context.curriculum_version)
            try:
                request = build(session)
            except ValueError as exc:
                raise CurriculumIssue(Issue(code="invalid_reference", reason=str(exc))) from exc
            return FrozenTurn(session=session, request=request).model_dump_json()

        claim = self.operations.reserve(
            learner_id, request_id, "teach_turn",
            json.dumps((session_id, learner_input.model_dump(mode="json"))), new_request,
        )
        frozen = FrozenTurn.model_validate_json(claim.worker_request_json)
        saved = TeachResult.model_validate_json(claim.result_json) if claim.result_json is not None else None
        return TurnClaim(session=frozen.session, request=frozen.request, saved=saved, token=claim.token)

    def finish_turn(
        self, learner_id: str, claim: TurnClaim, result: TeachResult, updated: TeachingSession | None = None,
    ) -> TeachResult:
        assert claim.token is not None
        request = claim.request
        session_id = claim.session.context.session_id
        operation = Operation(learner_id, request.request_id, "", claim.token)

        def accept(db: sqlite3.Connection) -> str | None:
            if self._get_session(db, learner_id, session_id) != claim.session:
                issue = Issue(code="conflict", reason="The session changed while the Tutor was working")
                return TeachResult(
                    request_id=request.request_id, action=request.action, references=request.references, issue=issue,
                ).model_dump_json()
            try:
                self._active_curriculum(db, learner_id, claim.session.context.curriculum_version)
            except CurriculumIssue as exc:
                return TeachResult(
                    request_id=request.request_id, action=request.action,
                    references=request.references, issue=exc.issue,
                ).model_dump_json()
            if result.issue is not None and result.issue.retryable:
                return None
            if updated is not None:
                db.execute(
                    "UPDATE study_sessions SET session_json = ? WHERE learner_id = ? AND session_id = ?",
                    (updated.model_dump_json(), learner_id, session_id),
                )
            return result.model_dump_json()

        saved = self.operations.apply(operation, accept)
        return TeachResult.model_validate_json(saved) if saved is not None else result
