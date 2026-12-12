# MVP data schema

The Orchestrator owns main database writes through its repository layer. Use a relational model with versioned curriculum records, private attempts, and append-only evidence. A structured field can be stored as validated JSON where it serves one owned record, such as the grading snapshot.

| Record | Key and important fields |
| --- | --- |
| Learner and authenticated session | Learner ID, account reference, credential verifiers, and revocable session ID with expiry |
| Goal preview | Learner ID, preview ID, goal text, interpretation, milestones, selected direction |
| Curriculum and published plan | Learner ID and version, preview reference, publication state, active pointer, previous version, reasons and sources |
| Course, outcome, topic, objective, milestone, edge | Version plus type-specific ID or edge pair; fields and references from [shared agent contracts](AGENT-CONTRACTS.md#curriculum-and-objective-identity) |
| Course progress and assignments | Learner, version and course; objective assignments, assignment revision, familiarity decision, review state, completion status and evidence references |
| Study session | Session ID and unique learner/version/course tuple; current objective, strategy and version, pending exercise or question, last turn and row revision |
| Transcript and worker reports | Session and sequential turn ID; learner input, accepted reply, activity and worker report reference |
| Learner profile and summary | Learner ID, explicit preferences and accessibility options; versioned summary with session, transcript cursor, and covered range |
| Evidence | Learner, version, course and objective where relevant, evidence kind, originating turn, response or attempt, status, assistance if applicable, correction or review reference |
| Assessment attempt | Attempt ID, owner, version, course, purpose, optional completion series ID, policy version, lifecycle state, public presentation, private snapshot, frozen submission, accepted grade |
| Completion series | Learner, plan version, course and policy version; first completion attempt, outstanding objectives, eligible evidence, terminal completion if earned |
| Operation | Learner, action and stable request ID, input fingerprint, target revision, reservation deadline, status, accepted output or issue, and retry references |
| Decision or correction | Action, scoped references, reason, and date; corrections can invalidate specific assessment evidence while preserving its origin |
| Assessment issue | Learner, attempt and item ID, description, review status, and any correction reference |

Use stable foreign keys and unique constraints for accepted turns, submissions, and effects. Enforce one active attempt per learner/version, one active completion series per learner/course/version, and one active curriculum per learner. Apply grade acceptance, objective evidence, and resulting course completion in one transaction. A background summary has its own revision and cursor, so its write cannot overwrite structured evidence.

The public attempt representation contains the presentation, status, and allowed feedback. Keep private snapshot fields behind the assessment worker path. Scope operations and joins to the authenticated learner. Use seeded demo accounts and resettable demo data for v1. For a pilot with real learners, the maintainer must be able to delete owned records, including transcripts, evidence, attempts, and per-learner caches, through the Orchestrator repository.

Reusable teaching entries live behind the [shared library interface](TEACHING-LIBRARY.md), outside the private learner records.

## Initial curriculum repository

The [SQLite slice](../backend/app/db/database.py) persists goal previews,
versioned plans, owned study sessions, and reserved operations. The proposal is one validated
JSON value per published version for this slice. Publication links it to an
owned preview with a foreign key and enforces one active version per learner.
Operations are keyed by learner and request ID and store the action, input
fingerprint, frozen request, expiry, claim token, and accepted result. The token
keeps an expired worker from applying effects after a newer claim takes over.
The reservation and result writes use separate short transactions.

The study slice stores a validated session value keyed by learner and session
ID. It enforces one session per learner, version, and course. The same
operation ledger reserves course entry and Tutor turns, so reusing a request
ID across these actions or curriculum mutations conflicts. A Tutor reservation
freezes both the starting session and the worker request. A Tutor commit checks
that the plan remains active and the starting session still matches. It writes
the updated session and accepted result together.

The authenticated HTTP slice stores a hash of each opaque learner session token,
its learner ID, and its expiration. Logout deletes the session row. The local
seed file supplies account credentials to the runtime; raw session tokens and
learner passwords are not written to the SQLite database.

The study session also stores the pending familiarity question, the IDs of
questions already issued, and any skipped instruction objectives. An accepted
answer adds self-report evidence and updates the question and assignment under
the same reserved operation, so it cannot be applied twice. Familiarity never
writes completion evidence or changes the course prerequisites.

The assessment slice adds an owned attempt record with a public presentation,
private grading snapshot, and frozen submission. A partial unique index
restricts active attempts to one per learner and curriculum version. The
versioned completion series preserves its frozen policy and demonstrated
objectives. An accepted grade, updated learner context, review assignment,
and any eligible course completion commit together. The roadmap and course
entry read the scoped completion rows.

The retry action records which original operation it targets. It reclaims
an expired lease on that same operation, which still holds the exact inputs.
Abandoning preparation closes its operation and the attempt in one
transaction, preventing a late result from reopening it. An
`assessment_issues` row stores the owner, attempt and item references,
learner's reason, creation time, and pending review status. Saving the
report and its replay receipt is atomic.

The study session stores the active strategy and its versioned instructions
along with accepted switches, each linked to an objective, a Tutor turn,
and the reason and signal for the switch. Objective summaries keep their
own revisions and transcript cursors under the private context record.
The Tutor result, strategy update, summary, and scoped evidence are
committed through the same accepted turn.

The session also tracks previously shown exercise IDs and practice prompts
by objective, and whether the pending exercise was fresh when offered. A confirmed advance
persists the next assigned objective and an incremented assignment
revision together with its replay result. After the last objective, the
active objective is empty and the assignment stays available for finish-study.

Replanning stores a revision row for the learner's new version with its
previous version, learner reason, and Planner rationale. The same
transaction updates the active pointer, inserts the replacement, and
settles unsubmitted attempts from the previous version. Submitted attempts
retain their original rows, policy, and grading operation. History joins
owned course sessions, assessment attempts, and completion records by
their saved version.
