# Develop and test each component

Start each implementation branch from the same team integration branch. The project requirements, workflow rules, and component specifications are indexed in the [project README](../../README.md). The [shared agent contracts](AGENT-CONTRACTS.md) define the worker boundary.

## Run locally

From the `agentic-learning-platform` directory, create a Python environment and install `backend/requirements-dev.txt`. Run one component with `PYTHONPATH=backend python -m pytest -q tests/<file>`. With uv, you can run the same suite without creating an environment manually:

```bash
PYTHONPATH=backend uv run --no-project --with-requirements backend/requirements-dev.txt pytest -q
```

The component tests use synthetic inputs and deterministic substitutes. After dependency installation they run without LibreChat, Docker, university site retrieval, or model credentials. The existing HTTP smoke tests run in process and use a temporary SQLite database.

| Area | Implementation entry point | Run this test file |
| --- | --- | --- |
| Planner | [Planner interface and request types](../backend/app/agents/planner/agent.py) | `test_planner.py` |
| Model-backed Planner | [Grounded Planner worker](../backend/app/agents/planner/worker.py) | `test_grounded_planner.py` |
| Tutor | [Tutor interface and request types](../backend/app/agents/tutor/agent.py) | `test_tutor.py` |
| Model-backed Tutor | [Grounded Tutor worker](../backend/app/agents/tutor/worker.py) and [runtime setup](../../TUTOR.md#run-against-a-configured-model) | `test_grounded_tutor.py` |
| Assessment | [Assessment interface and request types](../backend/app/agents/assessment/agent.py) | `test_assessment.py` |
| Learner Context | [Context projections and updates](../backend/app/agents/learning_context/agent.py) | `test_learning_context.py` |
| Orchestrator, tutoring | [Teaching turn and repository boundary](../backend/app/orchestrator/orchestrator.py) | `test_orchestrator.py` |
| Orchestrator, curriculum | [Goal preview, publication, and roadmap](../backend/app/orchestrator/workflows.py) | `test_curriculum_workflow.py` |
| Orchestrator, study | [Course entry and resume](../backend/app/orchestrator/study.py) | `test_course_study.py` |
| Orchestrator, familiarity | [Familiarity decisions and evidence](../backend/app/orchestrator/familiarity.py) | `test_familiarity.py` |
| Teaching Library | [Library lookup boundary](../backend/app/services/knowledge_service.py) | `test_teaching_library.py` |
| Orchestrator, assessment | [Assessment and progression](../backend/app/orchestrator/assessment.py) | `test_assessment_workflow.py` |
| Authenticated learner API | [Learner routes and views](../backend/app/api/learner_app.py) | `test_learner_api.py` |
| Together in the workbench | [Configured learner runtime](../backend/app/workbench.py) | `test_integrated_workbench.py` |
| Original learner API demo | [FastAPI routes](../backend/app/main.py) | `test_workbench_flow.py` |

## Replace a fixture with your implementation

- Implement the component's protocol and adapt the fixture in [conftest.py](../tests/conftest.py) to instantiate your implementation for its tests. Pass substitutes for dependencies you do not own. For example, test your Tutor against the library fixture and a fixed teaching request.
- Keep the [worker doubles](../tests/fakes/) usable for other teammates. The Orchestrator's tests explicitly depend on the fixture Tutor and repository. The Planner and Assessment protocols can be injected as their workflows are implemented.
- Extend the [two-course fixtures](../tests/component_fixtures.py) when a new scenario is useful across components. Keep provider calls and private learner data out of reusable fixtures.
- Check the full suite before merging. If a worker payload changes, update the Python type, the shared and component specifications, and the affected fixture in the same PR. Update the [LibreChat Action spec](../infra/librechat/workbench-action.json) if the learner HTTP API changes.

## What the baseline covers

The teaching slice reserves a stable worker request, builds an objective-scoped snapshot, validates a Tutor report, and saves the reply and practice evidence through a repository interface. The test repository is in memory. Tests cover retry identity, replay, cross-learner access to the fixture store, and reuse of an accepted observation in a subsequent teaching turn.

The component harness and the [LibreChat demo](../infra/librechat/README.md) are separate entry points. The original demo uses the deterministic routes in `main.py`. The separate authenticated learner service now connects the curriculum and study workflow to the HTTP boundary. It uses injected Planner and Tutor adapters. The fixtures establish shapes and representative flows. The full MVP acceptance cases still govern work such as production repository transactions, server-owned sessions, familiarity and replan workflows, source admission, and real teaching and assessment.

The study integration tests connect the Tutor harness to a SQLite repository,
publish a fixture curriculum, and resume from a reopened database. They exercise
the start-as-planned choice. Separate familiarity tests verify saved questions,
the two-prompt budget, scoped skips, and conservative fallback.
