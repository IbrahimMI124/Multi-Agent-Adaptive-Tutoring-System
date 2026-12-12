"""Store owned previews, versioned plans, and frozen Planner operations."""

import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from uuid import uuid4

from ..agents.planner.schemas import BuildResult, GoalPreview, PreviewResult, ReplanRequest, ReplanResult
from ..contracts.common import Contract, Issue
from ..contracts.models import CurriculumProposal, PublishedCurriculum
from .database import OrchestratorDatabase

PlannerResult = PreviewResult | BuildResult


class CurriculumIssue(Exception):
    """An issue the learner API can present without exposing stored records."""

    def __init__(self, issue: Issue):
        self.issue = issue
        super().__init__(issue.reason)


@dataclass(frozen=True)
class Operation:
    learner_id: str
    request_id: str
    worker_request_json: str
    token: str
    result_json: str | None = None


class CurriculumRevision(Contract):
    previous_version: int
    reason: str
    rationale: str


@dataclass(frozen=True)
class RoadmapRecord:
    curriculum: PublishedCurriculum
    active: bool
    completed: frozenset[str]
    study_sessions: dict[str, str]
    revision: CurriculumRevision | None


class CurriculumRepository:
    def __init__(
        self, database: OrchestratorDatabase, *, lease_seconds: float = 30,
        clock: Callable[[], float] = time.time,
    ):
        if lease_seconds <= 0:
            raise ValueError("Reservation lifetime must be positive")
        self.database = database
        self.lease_seconds = lease_seconds
        self.clock = clock

    def reserve(
        self, learner_id: str, request_id: str, action: str, input_json: str,
        new_request: Callable[[sqlite3.Connection], str],
    ) -> Operation:
        fingerprint = sha256(input_json.encode()).hexdigest()
        with self.database.transaction(write=True) as db:
            key = (learner_id, request_id)
            saved = self._matching(db, key, action, fingerprint)
            now = self.clock()
            if saved is not None:
                if saved["result_json"] is not None:
                    return Operation(learner_id, request_id, saved["worker_request_json"],
                                     saved["lease_token"], saved["result_json"])
                if saved["lease_until"] > now:
                    raise CurriculumIssue(Issue(
                        code="unavailable", reason="This request is still in progress", retryable=True,
                    ))
                return self._renew(db, saved, now)
            token = str(uuid4())
            frozen_request = new_request(db)
            db.execute(
                "INSERT INTO curriculum_operations "
                "(learner_id, request_id, action, input_fingerprint, worker_request_json, lease_token, lease_until) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (*key, action, fingerprint, frozen_request, token, now + self.lease_seconds),
            )
            return Operation(learner_id, request_id, frozen_request, token)

    def record(
        self, learner_id: str, request_id: str, action: str, input_json: str,
        effect: Callable[[sqlite3.Connection], str],
    ) -> str:
        """Commit a database-only action and its replay result together."""
        key = learner_id, request_id
        fingerprint = sha256(input_json.encode()).hexdigest()
        with self.database.transaction(write=True) as db:
            saved = self._matching(db, key, action, fingerprint)
            if saved is not None:
                assert saved["result_json"] is not None
                return saved["result_json"]
            result = effect(db)
            db.execute(
                "INSERT INTO curriculum_operations "
                "(learner_id, request_id, action, input_fingerprint, worker_request_json, lease_token, lease_until, "
                "result_json) VALUES (?, ?, ?, ?, '', '', 0, ?)",
                (*key, action, fingerprint, result),
            )
            return result

    @staticmethod
    def _matching(db: sqlite3.Connection, key: tuple[str, str], action: str, fingerprint: str) -> sqlite3.Row | None:
        saved = db.execute(
            "SELECT * FROM curriculum_operations WHERE learner_id = ? AND request_id = ?", key,
        ).fetchone()
        if saved is not None and (saved["action"], saved["input_fingerprint"]) != (action, fingerprint):
            raise CurriculumIssue(Issue(code="conflict", reason="Request ID was reused with different input"))
        return saved

    def reclaim(self, learner_id: str, request_id: str) -> Operation | None:
        """Reclaim an expired operation identified by the server."""
        with self.database.transaction(write=True) as db:
            saved = db.execute(
                "SELECT * FROM curriculum_operations WHERE learner_id = ? AND request_id = ?",
                (learner_id, request_id),
            ).fetchone()
            now = self.clock()
            if saved is None or saved["result_json"] is not None or saved["lease_until"] > now:
                return None
            return self._renew(db, saved, now)

    def _renew(self, db: sqlite3.Connection, saved: sqlite3.Row, now: float) -> Operation:
        token = str(uuid4())
        key = saved["learner_id"], saved["request_id"]
        db.execute(
            "UPDATE curriculum_operations SET lease_token = ?, lease_until = ? "
            "WHERE learner_id = ? AND request_id = ?",
            (token, now + self.lease_seconds, *key),
        )
        return Operation(*key, saved["worker_request_json"], token)

    @staticmethod
    def preview_for_build(db: sqlite3.Connection, learner_id: str, preview_id: str) -> GoalPreview:
        preview = CurriculumRepository.owned_preview(db, learner_id, preview_id)
        if CurriculumRepository._has_active(db, learner_id):
            raise CurriculumIssue(CurriculumRepository._active_issue())
        return preview

    @staticmethod
    def owned_preview(db: sqlite3.Connection, learner_id: str, preview_id: str) -> GoalPreview:
        row = db.execute(
            "SELECT preview_json FROM goal_previews WHERE learner_id = ? AND preview_id = ?",
            (learner_id, preview_id),
        ).fetchone()
        if row is None:
            raise CurriculumIssue(Issue(code="invalid_reference", reason="Goal preview is unavailable"))
        return GoalPreview.model_validate_json(row["preview_json"])

    @staticmethod
    def _curriculum_row(db: sqlite3.Connection, learner_id: str, version: int | None) -> sqlite3.Row:
        row = db.execute(
            "SELECT version, preview_id, proposal_json, active FROM curricula "
            "WHERE learner_id = ? AND (version = ? OR (? IS NULL AND active = 1))",
            (learner_id, version, version),
        ).fetchone()
        if row is None:
            reason = "No active curriculum is published" if version is None else "Curriculum is unavailable"
            raise CurriculumIssue(Issue(code="invalid_reference", reason=reason))
        return row

    @staticmethod
    def _published(row: sqlite3.Row) -> PublishedCurriculum:
        return PublishedCurriculum(
            version=row["version"], proposal=CurriculumProposal.model_validate_json(row["proposal_json"]),
        )

    def replan_base(self, db: sqlite3.Connection, learner_id: str, version: int) -> tuple[PublishedCurriculum, str]:
        row = self._curriculum_row(db, learner_id, version)
        if not row["active"]:
            raise CurriculumIssue(self._replan_conflict())
        return self._published(row), row["preview_id"]

    @staticmethod
    def _replan_conflict() -> Issue:
        return Issue(code="conflict", reason="The active curriculum changed. Read it before replanning.")

    @staticmethod
    def _has_active(db: sqlite3.Connection, learner_id: str) -> bool:
        return db.execute(
            "SELECT 1 FROM curricula WHERE learner_id = ? AND active = 1", (learner_id,),
        ).fetchone() is not None

    @staticmethod
    def _active_issue() -> Issue:
        return Issue(code="conflict", reason="An active curriculum already exists. Use replan to replace it.")

    def apply(
        self, claim: Operation, effect: Callable[[sqlite3.Connection], str | None],
    ) -> str | None:
        """Apply a claim once. Returning no result releases the claim for retry."""
        key = (claim.learner_id, claim.request_id)
        with self.database.transaction(write=True) as db:
            saved = db.execute(
                "SELECT lease_token, lease_until, result_json FROM curriculum_operations "
                "WHERE learner_id = ? AND request_id = ?", key,
            ).fetchone()
            if saved["result_json"] is not None:
                return saved["result_json"]
            if saved["lease_token"] != claim.token or saved["lease_until"] <= self.clock():
                raise CurriculumIssue(Issue(code="unavailable", reason="The reservation expired", retryable=True))
            result = effect(db)
            if result is None:
                db.execute(
                    "UPDATE curriculum_operations SET lease_until = ? WHERE learner_id = ? AND request_id = ?",
                    (self.clock(), *key),
                )
            else:
                db.execute(
                    "UPDATE curriculum_operations SET result_json = ? WHERE learner_id = ? AND request_id = ?",
                    (result, *key),
                )
            return result

    def finish(self, claim: Operation, result: PlannerResult) -> str:
        """Save a Planner result and its effects in one transaction."""
        def accept(db: sqlite3.Connection) -> str | None:
            if result.issue is not None and result.issue.retryable:
                return None
            accepted = result
            preview_id = result.references.preview_id
            if isinstance(result.output, GoalPreview):
                db.execute(
                    "INSERT INTO goal_previews VALUES (?, ?, ?)",
                    (claim.learner_id, preview_id, result.output.model_dump_json()),
                )
            elif isinstance(result.output, CurriculumProposal):
                if self._has_active(db, claim.learner_id):
                    accepted = result.model_copy(update={"output": None, "issue": self._active_issue()})
                else:
                    db.execute(
                        "INSERT INTO curricula (learner_id, version, preview_id, proposal_json, active) "
                        "VALUES (?, 1, ?, ?, 1)",
                        (claim.learner_id, preview_id, result.output.model_dump_json()),
                    )
            return accepted.model_dump_json()

        saved = self.apply(claim, accept)
        return saved if saved is not None else result.model_dump_json()

    def finish_replan(
        self, claim: Operation, request: ReplanRequest, result: ReplanResult,
        supersede_attempts: Callable[[sqlite3.Connection, str, int], None],
    ) -> str:
        learner_id = claim.learner_id
        previous = request.payload.curriculum.version

        def accept(db: sqlite3.Connection) -> str | None:
            if not self._curriculum_row(db, learner_id, previous)["active"]:
                return result.model_copy(update={"output": None, "issue": self._replan_conflict()}).model_dump_json()
            if result.issue is not None and result.issue.retryable:
                return None
            if result.output is not None:
                db.execute(
                    "UPDATE curricula SET active = 0 WHERE learner_id = ? AND version = ?",
                    (learner_id, previous),
                )
                db.execute(
                    "INSERT INTO curricula (learner_id, version, preview_id, proposal_json, active) VALUES (?, ?, ?, ?, 1)",
                    (learner_id, previous + 1, request.references.preview_id, result.output.proposal.model_dump_json()),
                )
                db.execute(
                    "INSERT INTO curriculum_revisions (learner_id, version, previous_version, reason, rationale) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (learner_id, previous + 1, previous, request.payload.reason, result.output.rationale),
                )
                supersede_attempts(db, learner_id, previous)
            return result.model_dump_json()

        saved = self.apply(claim, accept)
        return saved if saved is not None else result.model_dump_json()

    @staticmethod
    def completed_courses(db: sqlite3.Connection, learner_id: str, version: int) -> frozenset[str]:
        rows = db.execute(
            "SELECT course_id FROM course_completions WHERE learner_id = ? AND version = ?", (learner_id, version),
        )
        return frozenset(row["course_id"] for row in rows)

    def completions(self, learner_id: str, version: int) -> frozenset[str]:
        with self.database.transaction() as db:
            return self.completed_courses(db, learner_id, version)

    def get(self, learner_id: str, version: int) -> PublishedCurriculum:
        with self.database.transaction() as db:
            return self._published(self._curriculum_row(db, learner_id, version))

    def is_active(self, learner_id: str, version: int) -> bool:
        with self.database.transaction() as db:
            return bool(self._curriculum_row(db, learner_id, version)["active"])

    def read_roadmap(self, learner_id: str, version: int | None) -> RoadmapRecord:
        with self.database.transaction() as db:
            row = self._curriculum_row(db, learner_id, version)
            version = row["version"]
            revision = db.execute(
                "SELECT previous_version, reason, rationale FROM curriculum_revisions WHERE learner_id = ? AND version = ?",
                (learner_id, version),
            ).fetchone()
            sessions = db.execute(
                "SELECT course_id, session_id FROM study_sessions WHERE learner_id = ? AND version = ?",
                (learner_id, version),
            ).fetchall()
            return RoadmapRecord(
                curriculum=self._published(row), active=bool(row["active"]),
                completed=self.completed_courses(db, learner_id, version),
                study_sessions={session["course_id"]: session["session_id"] for session in sessions},
                revision=CurriculumRevision.model_validate(dict(revision)) if revision else None,
            )
