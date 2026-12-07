# How developers use the component guide

Start from the shared integration branch. Use the project specifications and worker contracts as the common source of truth. Install the development requirements, then run a component's pytest file with the backend directory on the Python import path. The fixture tests do not require a model, internet retrieval, or a running LibreChat instance. The HTTP smoke tests run locally with a temporary database.

Each component has its own entry point and tests. The Orchestrator has separate entries for scoped teaching, goal preview and publication, and study. Run the study tests to exercise course entry and resume against SQLite with fixture workers. This test covers the path where the learner chooses to start as planned. Replace a fixture with a real component in that component's tests, while keeping fixtures available for others. Run the full suite before merging. Coordinate schema changes with their specs, fixtures, and any affected LibreChat Action definition.

The isolated harness and the old LibreChat demo can run separately. The new backend workflow is checked with deterministic workers and temporary storage. Later work connects these pieces to the authenticated learner API.

Run the learner API test file to exercise the new authenticated routes, ownership, and browser and Action session transports. The older in-process HTTP smoke test still exercises the disposable original API.

The familiarity suite adds restart recovery for an exact pending prompt, a focused follow-up limit, conservative skips, and protection against late Planner responses. The authenticated test also verifies all instruction can be skipped without unlocking the successor.

Run the assessment workflow test file to verify the authenticated fail, review, verification, and unlock sequence against fixed workers.
