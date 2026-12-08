# What the database specification describes

The Orchestrator owns writes to learner records. The full data design separates learner identity and sessions, previews and versions, syllabus identities, progress, study sessions and transcripts, profiles and evidence, private assessments, completion series, operations, corrections, and issue reports. Key each record within its appropriate learner and version scope. Use uniqueness to apply accepted effects once. Keep private assessment fields out of learner views. Teaching Library material has its own shared store.

The implemented portion creates previews, curriculum versions, study sessions, and a shared operation ledger. A session stores its assignment, strategy, transcript, and pending exercise together and is unique per learner, version, and course. It stores a validated proposal as JSON per version. A publication references a preview owned by the same learner and SQLite enforces one active version per learner. A request reservation records the action, fingerprint, frozen inputs, expiration, and claim token. The accepted output or terminal issue is stored for replay. Reserving a call and accepting its result happen in distinct transactions. A replacement claim's token prevents late results from writing over it. The request ID spans curriculum, course entry, and teaching operations. A Tutor reservation freezes both the starting state and request. Acceptance checks the active plan and matching session, then commits any state change alongside the result.

Learner session storage adds a token hash, learner ID, and expiry. Sign-out removes the row. The local seed configuration supplies passwords to the runtime. SQLite preserves no raw token or password.

A study session now records the pending familiarity question, issued question IDs, and skipped instruction IDs. One reserved operation commits the new answer evidence and assignment together. These effects never change course completion.

An owned attempt row stores its indexed state, presentation, private snapshot, and frozen submission. Keep only one active attempt per learner and version. The completion series freezes policy and eligibility. Accept the grade and all associated evidence, review, and completion writes atomically.

Assessment recovery records which original operation a retry refers to. That operation keeps its frozen payload. Abandonment settles the attempt and unfinished preparation together. An issue row includes the learner, attempt and item, reason, review status, and creation time. The receipt and issue are committed together.

The saved session stores active versioned teaching instructions and the history of accepted switches. A switch records its objective, turn, reason, and signal. Objective summaries have their own revisions and cursors. The accepted result, context and strategy changes commit together.

The session saves exercise IDs, known practice prompt fingerprints, and whether the pending practice was fresh. A revision change and the advance result commit together. The final move clears the active objective and preserves the assignment for finish-study confirmation.

A replacement has a revision record containing its previous version, learner reason, and Planner rationale. Publish the version and close prior unsubmitted attempts together. Grade already-submitted work within its original version, and join the older session and result records for history.
