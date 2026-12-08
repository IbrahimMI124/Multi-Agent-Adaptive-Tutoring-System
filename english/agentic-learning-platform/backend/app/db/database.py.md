# How the curriculum database works

Opening the repository for a SQLite file creates the following structures if they do not already exist. Reopening the file preserves their records.

| Stored record | Identity and rules |
| --- | --- |
| Goal preview | A learner and a preview ID uniquely identify the saved preview. Its contents are stored as JSON. |
| Curriculum | A learner and a positive version number identify the proposal. It records the preview it came from, the full proposal, and whether the version is active. That preview must exist under the same learner. SQLite allows at most one active curriculum per learner. |
| Study session | The learner and session ID identify the saved session. The learner, version, and course can have only one session. The curriculum version must belong to that learner. The session snapshot is stored as JSON. |
| Orchestrator operation | A learner and a request ID identify the operation. The row stores its action, fingerprint of the caller's inputs, serialized worker request, current claim token, expiration time, and any terminal result. |

Each transaction opens its own connection to the same file. Foreign keys are checked on each connection, and SQLite waits up to five seconds for a busy database. A write transaction claims its write lock before inspecting state. A read transaction simply begins a consistent read. On success, the transaction commits. If an exception escapes, it rolls back. The connection closes in either case.

The database layer supplies storage rules. The repository decides when to accept a result and what to write.

The authenticated slice adds a learner session table. The token digest identifies the session, which stores its learner and expiry. Authentication owns issuing and revoking these rows.

Assessment storage adds versioned completion series, owned attempts, and course completions. A partial unique index permits one preparing, open, or grading attempt per learner and version.

Create a table for assessment issues with a compound reference to the owner’s saved attempt. Each row records the report ID, item ID, learner’s reason, creation time, and review status.

Store one revision row for each replacement version. It references both owned curriculum versions and records the learner’s reason and the Planner’s rationale.
