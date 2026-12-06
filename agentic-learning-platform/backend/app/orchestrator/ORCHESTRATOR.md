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
The current slice treats prerequisites as outstanding until the assessment
workflow can record completions. Progress changes and replan remain separate implementation steps. The original
LibreChat demo routes still run their existing workbench workflow.

Run `PYTHONPATH=backend python -m pytest -q tests/test_curriculum_workflow.py`
from the implementation directory with the development requirements installed.

## Implemented study entry and resume

[CourseStudy](study.py) implements the explicit start-as-planned choice for an
available course in the active curriculum. It saves one session per learner,
version, and course with the mandatory objectives in syllabus order, the first
active objective, and the versioned guided-practice strategy. The separate
Planner familiarity conversation is still to be wired.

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
does not offer familiarity, assessment, progression updates, or replan.
