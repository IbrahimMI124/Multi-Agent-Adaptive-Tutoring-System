"""SQLite schema and transaction boundary for the Orchestrator."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS learner_sessions (
    token_digest TEXT PRIMARY KEY NOT NULL,
    learner_id TEXT NOT NULL,
    expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS goal_previews (
    learner_id TEXT NOT NULL,
    preview_id TEXT NOT NULL,
    preview_json TEXT NOT NULL,
    PRIMARY KEY (learner_id, preview_id)
);

CREATE TABLE IF NOT EXISTS curricula (
    learner_id TEXT NOT NULL,
    version INTEGER NOT NULL CHECK (version > 0),
    preview_id TEXT NOT NULL,
    proposal_json TEXT NOT NULL,
    active INTEGER NOT NULL CHECK (active IN (0, 1)),
    PRIMARY KEY (learner_id, version),
    FOREIGN KEY (learner_id, preview_id) REFERENCES goal_previews (learner_id, preview_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS one_active_curriculum
ON curricula (learner_id) WHERE active = 1;

CREATE TABLE IF NOT EXISTS curriculum_revisions (
    learner_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    previous_version INTEGER NOT NULL,
    reason TEXT NOT NULL,
    rationale TEXT NOT NULL,
    PRIMARY KEY (learner_id, version),
    FOREIGN KEY (learner_id, version) REFERENCES curricula (learner_id, version),
    FOREIGN KEY (learner_id, previous_version) REFERENCES curricula (learner_id, version)
);

CREATE TABLE IF NOT EXISTS study_sessions (
    learner_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    course_id TEXT NOT NULL,
    session_json TEXT NOT NULL,
    PRIMARY KEY (learner_id, session_id),
    UNIQUE (learner_id, version, course_id),
    FOREIGN KEY (learner_id, version) REFERENCES curricula (learner_id, version)
);

CREATE TABLE IF NOT EXISTS assessment_series (
    learner_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    course_id TEXT NOT NULL,
    series_json TEXT NOT NULL,
    PRIMARY KEY (learner_id, version, course_id),
    FOREIGN KEY (learner_id, version) REFERENCES curricula (learner_id, version)
);

CREATE TABLE IF NOT EXISTS assessment_attempts (
    learner_id TEXT NOT NULL,
    attempt_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    course_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    state TEXT NOT NULL,
    attempt_json TEXT NOT NULL,
    PRIMARY KEY (learner_id, attempt_id),
    FOREIGN KEY (learner_id, version) REFERENCES curricula (learner_id, version),
    FOREIGN KEY (learner_id, session_id) REFERENCES study_sessions (learner_id, session_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS one_active_assessment
ON assessment_attempts (learner_id, version)
WHERE state IN ('preparing', 'open', 'grading');

CREATE TABLE IF NOT EXISTS assessment_issues (
    learner_id TEXT NOT NULL,
    report_id TEXT NOT NULL,
    attempt_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (learner_id, report_id),
    FOREIGN KEY (learner_id, attempt_id) REFERENCES assessment_attempts (learner_id, attempt_id)
);

CREATE TABLE IF NOT EXISTS course_completions (
    learner_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    course_id TEXT NOT NULL,
    PRIMARY KEY (learner_id, version, course_id),
    FOREIGN KEY (learner_id, version) REFERENCES curricula (learner_id, version)
);

CREATE TABLE IF NOT EXISTS curriculum_operations (
    learner_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    action TEXT NOT NULL,
    input_fingerprint TEXT NOT NULL,
    worker_request_json TEXT NOT NULL,
    lease_token TEXT NOT NULL,
    lease_until REAL NOT NULL,
    result_json TEXT,
    PRIMARY KEY (learner_id, request_id)
);
"""


class OrchestratorDatabase:
    def __init__(self, path: Path):
        self.path = path
        with self.transaction(write=True) as connection:
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    connection.execute(statement)

    @contextmanager
    def transaction(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()
