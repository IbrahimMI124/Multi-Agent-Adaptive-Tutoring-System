"""SQLite reservations, attempts, and completion effects for owned assessments."""

import sqlite3

from ..contracts.common import Issue
from ..orchestrator.assessment_state import AssessmentIssueReceipt, Attempt, Series
from ..orchestrator.orchestrator import TeachingSession
from .repositories import CurriculumIssue, CurriculumRepository
from .study_repository import StudyRepository


class AssessmentRepository:
    def __init__(self, operations: CurriculumRepository):
        self.operations = operations

    @staticmethod
    def get_in(db: sqlite3.Connection, learner_id: str, attempt_id: str) -> Attempt:
        row = db.execute(
            "SELECT attempt_json FROM assessment_attempts WHERE learner_id = ? AND attempt_id = ?",
            (learner_id, attempt_id),
        ).fetchone()
        if row is None:
            raise CurriculumIssue(Issue(code="invalid_reference", reason="Assessment attempt is unavailable"))
        return Attempt.model_validate_json(row["attempt_json"])

    def get(self, learner_id: str, attempt_id: str) -> Attempt:
        with self.operations.database.transaction() as db:
            return self.get_in(db, learner_id, attempt_id)

    @staticmethod
    def add(db: sqlite3.Connection, learner_id: str, attempt: Attempt) -> None:
        db.execute(
            "INSERT INTO assessment_attempts "
            "(learner_id, attempt_id, version, course_id, session_id, state, attempt_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (learner_id, attempt.id, attempt.curriculum_version, attempt.course_id,
             attempt.session_id, attempt.status, attempt.model_dump_json()),
        )

    @staticmethod
    def save(db: sqlite3.Connection, learner_id: str, attempt: Attempt) -> None:
        db.execute(
            "UPDATE assessment_attempts SET state = ?, attempt_json = ? WHERE learner_id = ? AND attempt_id = ?",
            (attempt.status, attempt.model_dump_json(), learner_id, attempt.id),
        )

    @staticmethod
    def pending_operation(db: sqlite3.Connection, learner_id: str, attempt: Attempt) -> sqlite3.Row | None:
        action = {"preparing": "start_assessment", "grading": "submit_assessment"}.get(attempt.status)
        if action is None:
            return None
        return db.execute(
            "SELECT request_id, lease_until FROM curriculum_operations "
            "WHERE learner_id = ? AND action = ? AND result_json IS NULL "
            "AND CASE WHEN json_valid(worker_request_json) "
            "THEN json_extract(worker_request_json, '$.references.attempt_id') END = ?",
            (learner_id, action, attempt.id),
        ).fetchone()

    def can_retry(self, learner_id: str, attempt: Attempt) -> bool:
        with self.operations.database.transaction() as db:
            operation = self.pending_operation(db, learner_id, attempt)
            return operation is not None and operation["lease_until"] <= self.operations.clock()

    def abandon(
        self, db: sqlite3.Connection, learner_id: str, attempt: Attempt, issue: Issue | None = None,
    ) -> Attempt:
        operation = self.pending_operation(db, learner_id, attempt)
        closed = attempt.model_copy(update={"status": "abandoned", "issue": issue})
        self.save(db, learner_id, closed)
        if operation is not None:
            db.execute(
                "UPDATE curriculum_operations SET result_json = ? WHERE learner_id = ? AND request_id = ?",
                (closed.model_dump_json(), learner_id, operation["request_id"]),
            )
        return closed

    def supersede_unsubmitted(self, db: sqlite3.Connection, learner_id: str, version: int) -> None:
        rows = db.execute(
            "SELECT attempt_json FROM assessment_attempts WHERE learner_id = ? AND version = ? "
            "AND state IN ('preparing', 'open')",
            (learner_id, version),
        ).fetchall()
        for row in rows:
            attempt = Attempt.model_validate_json(row["attempt_json"])
            self.abandon(db, learner_id, attempt, Issue(
                code="superseded", reason="This unsubmitted attempt closed when a replacement curriculum was published.",
            ))

    @staticmethod
    def save_issue(
        db: sqlite3.Connection, learner_id: str, receipt: AssessmentIssueReceipt, reason: str, created_at: float,
    ) -> None:
        db.execute(
            "INSERT INTO assessment_issues "
            "(learner_id, report_id, attempt_id, item_id, reason, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (learner_id, receipt.report_id, receipt.attempt_id, receipt.item_id, reason, receipt.status, created_at),
        )

    @staticmethod
    def series(db: sqlite3.Connection, learner_id: str, version: int, course_id: str) -> Series | None:
        row = db.execute(
            "SELECT series_json FROM assessment_series WHERE learner_id = ? AND version = ? AND course_id = ?",
            (learner_id, version, course_id),
        ).fetchone()
        return Series.model_validate_json(row["series_json"]) if row else None

    @staticmethod
    def save_series(db: sqlite3.Connection, learner_id: str, version: int, course_id: str, series: Series) -> None:
        db.execute(
            "INSERT INTO assessment_series VALUES (?, ?, ?, ?) "
            "ON CONFLICT (learner_id, version, course_id) DO UPDATE SET series_json = excluded.series_json",
            (learner_id, version, course_id, series.model_dump_json()),
        )

    @staticmethod
    def study(db: sqlite3.Connection, learner_id: str, session_id: str) -> TeachingSession:
        return StudyRepository._get_session(db, learner_id, session_id)

    @staticmethod
    def save_study(db: sqlite3.Connection, learner_id: str, session: TeachingSession) -> None:
        db.execute(
            "UPDATE study_sessions SET session_json = ? WHERE learner_id = ? AND session_id = ?",
            (session.model_dump_json(), learner_id, session.context.session_id),
        )

    @staticmethod
    def history(db: sqlite3.Connection, learner_id: str, version: int, course_id: str) -> tuple[Attempt, ...]:
        rows = db.execute(
            "SELECT attempt_json FROM assessment_attempts WHERE learner_id = ? AND version = ? AND course_id = ?",
            (learner_id, version, course_id),
        )
        return tuple(Attempt.model_validate_json(row["attempt_json"]) for row in rows)

    @staticmethod
    def complete(db: sqlite3.Connection, learner_id: str, version: int, course_id: str) -> None:
        db.execute("INSERT OR IGNORE INTO course_completions VALUES (?, ?, ?)", (learner_id, version, course_id))
