# How developers use the component guide

Start from the shared integration branch. Use the project specifications and worker contracts as the common source of truth. Install the development requirements, then run a component's pytest file with the backend directory on the Python import path. The fixture tests do not require a model, internet retrieval, or a running LibreChat instance. The HTTP smoke tests run locally with a temporary database.

Each component has its own entry point and tests. The Orchestrator now has two entries: its earlier scoped Tutor turn and the new goal-preview, publication, and roadmap workflow. Use the new curriculum workflow test file for the second entry. Replace a fixture with a real component in that component's tests, while keeping fixtures available for others. Run the full suite before merging. Coordinate schema changes with their specs, fixtures, and any affected LibreChat Action definition.

The isolated harness and the old LibreChat demo can run separately. The new backend workflow is checked with deterministic workers and temporary storage. Later work connects these pieces to the authenticated learner API.
