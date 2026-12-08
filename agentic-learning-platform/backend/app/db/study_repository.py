"""Durable course sessions and Tutor turns under the Orchestrator's ownership."""

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import model_validator

from ..agents.tutor.schemas import LearnerInput, TeachRequest, TeachResult
from ..contracts.common import Contract, Issue
from ..contracts.models import CurriculumProposal, PublishedCurriculum
from ..orchestrator.orchestrator import TeachingSession, TurnClaim
from .repositories import CurriculumIssue, CurriculumRepository, Operation


class FrozenTurn(Contract):
    session: TeachingSession
    request: TeachRequest


class StudyUpdate(Contract):
    session: TeachingSession | None = None
    issue: Issue | None = None

    @model_validator(mode="after")
    def exactly_one_outcome(self):
        if (self.session is None) == (self.issue is None):
            raise ValueError("A familiarity update returns either the session or an issue")
        return self


@dataclass(frozen=True)
class StudyHistory:
    curriculum_active: bool
    active_attempt_id: str | None
    assessment_attempt_ids: tuple[str, ...]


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

    @staticmethod
    def _save_session(db: sqlite3.Connection, learner_id: str, session: TeachingSession) -> None:
        db.execute(
            "UPDATE study_sessions SET session_json = ? WHERE learner_id = ? AND session_id = ?",
            (session.model_dump_json(), learner_id, session.context.session_id),
        )

    def open(
        self, learner_id: str, request_id: str, version: int, course_id: str,
        build: Callable[[PublishedCurriculum, frozenset[str]], TeachingSession],
        check_familiarity: Callable[[TeachingSession], TeachingSession] | None = None,
    ) -> TeachingSession:
        def new_session(db: sqlite3.Connection) -> str:
            row = self._active_curriculum(db, learner_id, version)
            curriculum = PublishedCurriculum(
                version=version, proposal=CurriculumProposal.model_validate_json(row["proposal_json"]),
            )
            return build(curriculum, self.operations.completed_courses(db, learner_id, version)).model_dump_json()

        # Keep the original fingerprint for existing start-as-planned requests.
        inputs = (version, course_id) if check_familiarity is None else (version, course_id, False)
        claim = self.operations.reserve(
            learner_id, request_id, "open_course", json.dumps(inputs), new_session,
        )
        if claim.result_json is not None:
            return TeachingSession.model_validate_json(claim.result_json)

        def existing(db: sqlite3.Connection) -> sqlite3.Row | None:
            return db.execute(
                "SELECT session_json FROM study_sessions WHERE learner_id = ? AND version = ? AND course_id = ?",
                (learner_id, version, course_id),
            ).fetchone()

        proposed = TeachingSession.model_validate_json(claim.worker_request_json)
        if check_familiarity is not None:
            with self.operations.database.transaction() as db:
                needs_initial_question = existing(db) is None
            if needs_initial_question:
                proposed = check_familiarity(proposed)
        serialized = proposed.model_dump_json()

        def insert_or_read(db: sqlite3.Connection) -> str:
            self._active_curriculum(db, learner_id, version)
            saved = existing(db)
            if saved is not None:
                return saved["session_json"]
            db.execute(
                "INSERT INTO study_sessions (learner_id, session_id, version, course_id, session_json) "
                "VALUES (?, ?, ?, ?, ?)",
                (learner_id, proposed.context.session_id, version, course_id, serialized),
            )
            return serialized

        result = self.operations.apply(claim, insert_or_read)
        assert result is not None
        return TeachingSession.model_validate_json(result)

    def resume(self, learner_id: str, session_id: str) -> TeachingSession:
        with self.operations.database.transaction() as db:
            return self._get_session(db, learner_id, session_id)

    def advance(
        self, learner_id: str, request_id: str, session_id: str, inputs: dict,
        update: Callable[[TeachingSession, CurriculumProposal], TeachingSession],
    ) -> TeachingSession:
        def accept(db: sqlite3.Connection) -> str:
            state = self._get_session(db, learner_id, session_id)
            version = state.context.curriculum_version
            active = self._active_curriculum(db, learner_id, version)
            if self.active_attempt(db, learner_id, version):
                raise CurriculumIssue(Issue(code="conflict", reason="Finish or close the active assessment first"))
            proposal = CurriculumProposal.model_validate_json(active["proposal_json"])
            advanced = update(state, proposal)
            self._save_session(db, learner_id, advanced)
            return advanced.model_dump_json()

        saved = self.operations.record(
            learner_id, request_id, "advance_objective", json.dumps((session_id, inputs)), accept,
        )
        return TeachingSession.model_validate_json(saved)

    def reserve_familiarity(
        self, learner_id: str, session_id: str, request_id: str, inputs: dict,
    ) -> Operation:
        def freeze(db: sqlite3.Connection) -> str:
            session = self._get_session(db, learner_id, session_id)
            self._active_curriculum(db, learner_id, session.context.curriculum_version)
            return session.model_dump_json()

        return self.operations.reserve(
            learner_id, request_id, "respond_to_familiarity", json.dumps((session_id, inputs)), freeze,
        )

    def finish_familiarity(
        self, claim: Operation, expected: TeachingSession, outcome: StudyUpdate,
    ) -> TeachingSession:
        def accept(db: sqlite3.Connection) -> str:
            session_id = expected.context.session_id
            try:
                current = self._get_session(db, claim.learner_id, session_id)
                self._active_curriculum(db, claim.learner_id, current.context.curriculum_version)
            except CurriculumIssue as exc:
                return StudyUpdate(issue=exc.issue).model_dump_json()
            if current != expected:
                return StudyUpdate(issue=Issue(
                    code="conflict", reason="The study session changed; resume it before answering again",
                )).model_dump_json()
            if outcome.session is not None:
                self._save_session(db, claim.learner_id, outcome.session)
            return outcome.model_dump_json()

        saved = self.operations.apply(claim, accept)
        assert saved is not None
        return self.read_study_update(saved)

    @staticmethod
    def read_study_update(saved: str) -> TeachingSession:
        outcome = StudyUpdate.model_validate_json(saved)
        if outcome.issue is not None:
            raise CurriculumIssue(outcome.issue)
        assert outcome.session is not None
        return outcome.session

    @staticmethod
    def active_attempt(db: sqlite3.Connection, learner_id: str, version: int) -> sqlite3.Row | None:
        return db.execute(
            "SELECT attempt_id, session_id, state FROM assessment_attempts "
            "WHERE learner_id = ? AND version = ? AND state IN ('preparing', 'open', 'grading')",
            (learner_id, version),
        ).fetchone()

    def history(self, learner_id: str, session: TeachingSession) -> StudyHistory:
        with self.operations.database.transaction() as db:
            row = db.execute(
                "SELECT active FROM curricula WHERE learner_id = ? AND version = ?",
                (learner_id, session.context.curriculum_version),
            ).fetchone()
            assert row is not None
            attempts = db.execute(
                "SELECT attempt_id, state FROM assessment_attempts WHERE learner_id = ? AND session_id = ? "
                "ORDER BY rowid DESC",
                (learner_id, session.context.session_id),
            ).fetchall()
            pending = next((a["attempt_id"] for a in attempts if a["state"] in ("preparing", "open", "grading")), None)
            return StudyHistory(bool(row["active"]), pending, tuple(a["attempt_id"] for a in attempts))

    def reserve_turn(
        self, learner_id: str, session_id: str, request_id: str, learner_input: LearnerInput,
        build: Callable[[TeachingSession], TeachRequest],
    ) -> TurnClaim:
        def new_request(db: sqlite3.Connection) -> str:
            session = self._get_session(db, learner_id, session_id)
            self._active_curriculum(db, learner_id, session.context.curriculum_version)
            if self.active_attempt(db, learner_id, session.context.curriculum_version):
                raise CurriculumIssue(Issue(code="conflict", reason="Finish or close the active assessment before tutoring"))
            if session.familiarity_question is not None:
                raise CurriculumIssue(Issue(code="conflict", reason="Answer or skip the pending familiarity question first"))
            if session.objective is None:
                reason = "Confirm the finished assignment" if session.instruction_finished else (
                    "Instruction was skipped. Proceed to completion assessment."
                )
                raise CurriculumIssue(Issue(code="conflict", reason=reason))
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
            if (self._get_session(db, learner_id, session_id) != claim.session
                    or self.active_attempt(db, learner_id, claim.session.context.curriculum_version)):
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
                self._save_session(db, learner_id, updated)
            return result.model_dump_json()

        saved = self.operations.apply(operation, accept)
        return TeachResult.model_validate_json(saved) if saved is not None else result
