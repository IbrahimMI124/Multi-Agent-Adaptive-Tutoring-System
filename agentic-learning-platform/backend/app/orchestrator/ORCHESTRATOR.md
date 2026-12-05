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
Because this slice handles new routes, it treats every prerequisite as
outstanding. Course entry, progress changes, replan, and wiring to authenticated
FastAPI routes remain separate implementation steps. The LibreChat demo routes
still run their existing workbench workflow.

Run `PYTHONPATH=backend python -m pytest -q tests/test_curriculum_workflow.py`
from the implementation directory with the development requirements installed.
