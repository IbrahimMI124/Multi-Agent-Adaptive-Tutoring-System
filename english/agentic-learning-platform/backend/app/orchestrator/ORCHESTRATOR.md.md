# What the Orchestrator implementation guide tells the team

Start with the project-level Orchestrator specification and the learner workflow document. The workbench already includes a teaching harness with a fixture Tutor and an in-memory turn store.

The new curriculum slice is a separate entry point. Supply an authenticated learner identity, a repository, and a Planner. The workflow previews goals, publishes the first route, and reads a saved version. The repository runs a short reservation transaction, the Planner runs outside it, and a final short transaction accepts the result. Set a timeout in the Planner adapter. The reservation deadline prevents expired work from changing records and controls when a retry is possible.

The initial roadmap shows all syllabi and lists outstanding prerequisites. The next implementation steps are course entry, progress changes, replan, and authenticated HTTP wiring. The old workbench routes still serve the LibreChat demo.

With the development requirements installed, run the curriculum workflow test file from the Python project directory.
