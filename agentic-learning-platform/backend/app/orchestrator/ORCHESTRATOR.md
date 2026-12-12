# Learning Orchestrator

See the canonical [Learning Orchestrator specification](../../../../LEARNING_ORCHESTRATOR.md) and the [learner workflow contracts](../../../docs/WORKFLOWS.md).

The [component harness](../../../docs/COMPONENT-DEVELOPMENT.md) provides a scoped teaching turn, a fixture Tutor, and an in-memory repository for isolated development.

## Implemented curriculum slice

[CurriculumWorkflow](workflows.py) accepts a learner identity resolved by its caller
and an injected Planner. It runs goal preview, initial curriculum publication,
and versioned roadmap reads. The repository reserves a request before the Planner
call and commits the accepted result and its effect together. The Planner call
runs outside the database transaction. The caller's Planner adapter must impose
its own timeout. The database reservation determines whether a result can still
be accepted and when the request can be retried.

A new roadmap exposes every syllabus and lists the blockers for each course.
The roadmap and course entry use the saved completion records for the
learner's version. Replan remains a separate implementation step. The original
LibreChat demo routes still run their existing workbench workflow.

Run `PYTHONPATH=backend python -m pytest -q tests/test_curriculum_workflow.py`
from the implementation directory with the development requirements installed.

## Implemented study entry and resume

[CourseStudy](study.py) implements the explicit start-as-planned choice for an
available course in the active curriculum. It saves one session per learner,
version, and course with the mandatory objectives in syllabus order, the first
active objective, and the versioned guided-practice strategy. For a new session, the learner can instead opt in to the optional
Planner familiarity conversation.

Use [StudyRepository](../db/study_repository.py) both for entry and resume and
as the Tutor Orchestrator's turn store. A fresh re-entry or resume reads the
current state. Repeating the same open request ID replays its original result.
An accepted Tutor turn saves the transcript, practice evidence, pending exercise,
and result together. A conflicting or late turn cannot replace a later accepted
update. The caller supplies an already resolved learner ID.

The offline entry, resume, and persistence tests are in
`tests/test_course_study.py`.

## Authenticated curriculum and study API

The [learner app](../api/learner_app.py) serves preview, publication, roadmap,
start-as-planned entry, teaching, and resume. It obtains learner identity from a
server-side session and projects only the learner-facing study data. The seeded
[workbench](../workbench.py) supplies deterministic Planner and Tutor adapters.
The [LibreChat setup guide](../../../infra/librechat/README.md) describes how to
provision each learner's private agent and test the actual Action calls. The API
also lets learners answer the saved familiarity question or continue as planned.
The assessment workflow exposes preparation, submission, resume, and progression.
Replan remains a separate slice.

## Implemented optional familiarity

[Familiarity](familiarity.py) accepts one initial prompt and at most one focused
follow-up. The Orchestrator stores the exact question and counts the prompts
already issued. It records each accepted answer as self-reported evidence for the
question's objectives. It accepts only scoped skip recommendations that cite
evidence for each affected objective. Uncertain objectives remain assigned.
If the Planner fails or returns an invalid question, use the planned assignment.

Familiarity affects only instruction. If all required instruction is skipped,
the session's next action is the normal completion assessment, with the same
mandatory scope. Familiarity itself creates no attempt and clears no prerequisite.
The offline [familiarity tests](../../../tests/test_familiarity.py) cover
restart recovery, prompt budget, stale answers, and skip behavior.

## Implemented assessment and progression

[AssessmentWorkflow](assessment.py) accepts confirmation of the current
assignment revision, reserves an owned attempt, and freezes the final answers
before invoking the Assessment Engine. The authenticated API returns the
public presentation and objective feedback. The grading snapshot and keys
stay on the server. Retry by saved attempt ID after a timeout or expired
reservation. The Orchestrator reclaims the original operation and runs the
worker with its stored inputs. An unsubmitted attempt can be abandoned to
restore the saved assignment. A learner can report a presented item and
receive a reference for maintainer review.

A completion attempt assesses every mandatory objective. The Orchestrator
retains demonstrated evidence in the course's versioned completion series,
assigns review for outstanding objectives, and scopes fresh verification to
those objectives. A targeted check adds graded evidence without changing
clearance. When every mandatory objective is demonstrated in a completion
series, the Orchestrator saves completion in the same transaction as the
grade and unlocks eligible courses.

## Implemented teaching strategy and context

[Strategy selection](pedagogy.py) uses three versioned strategies. The Tutor
can name one when recommending reconsideration. The Orchestrator accepts a
supported change for an explicit learner request or after two distinct
difficulty turns for the same objective since the last switch, including an
observation from a submitted exercise. It saves the selection, reason,
evidence references, and originating turn with the accepted teaching result.
The next request carries the selected instructions and scoped context. See the
[research basis](../../../docs/PEDAGOGY-AND-ASSESSMENT.md).

The context helper refreshes an objective's summary after 12 unsummarized
turns or 12,000 characters. It stores bounded excerpts and a cursor. Later
Tutor requests carry that summary and subsequent scoped turns alongside
the latest relevant structured evidence.

## Implemented objective navigation

Before suggesting that the learner move on after assisted practice, the Tutor
offers a fresh unaided task and reports what the learner could do. The
Orchestrator uses scoped evidence to explain the suggestion and waits for
the learner to confirm the move. Independent practice can inform that
suggestion. Eligible assessment evidence determines course completion.
See the [research basis](../../../docs/PEDAGOGY-AND-ASSESSMENT.md#how-the-orchestrator-directs-teaching).

Keep the pending exercise available until the learner answers it or explicitly
sets it aside. On confirmation, persist the next objective in the saved
assignment. Use the existing finish-study and assessment flow when the
assignment is done.

Verify in LibreChat and against the learner API that a hinted answer leaves a
fresh unaided task available, a confirmed advance survives resume, and
duplicate or stale requests cannot advance twice or close a newer exercise.
Cover both an ordinary assignment and a focused review assignment. Confirm
that completing instruction leaves the course awaiting its formal result.

## Implemented curriculum replanning

The curriculum workflow freezes the learner reason, expected active version,
and any owned updated preview before calling the Planner. It accepts a
structurally valid replacement with a matching goal and direction and a
rationale. Publication checks that the original is still active and closes
its unsubmitted attempts in the same transaction.

The learner can read the active roadmap directly and inspect earlier versions,
study sessions, and assessment results. A previously submitted attempt can
finish within its original version. New-version course clearance uses that
version's own evidence. [Research basis for assessment scope](../../../docs/PEDAGOGY-AND-ASSESSMENT.md#how-assessment-supports-course-decisions)

## Further implementation

Replace the deterministic adapters behind their existing contracts and rerun
the workflow tests and LibreChat checks.
