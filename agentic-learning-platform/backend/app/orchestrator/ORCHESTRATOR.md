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

## Further implementation order

1. **Teaching and context.** Let the Tutor suggest a durable teaching strategy,
   validate and save it in the Orchestrator, and apply it to the next turn.
   Advance through assigned objectives and refresh summaries by cursor.
2. **Replan.** Publish another version, preserve history and scoped evidence,
   and prevent old operations from changing active progress.
3. **Worker integration.** Replace the deterministic adapters behind their
   existing contracts and rerun the workflow tests and LibreChat checks.
