# How the learner workbench starts

Read the SQLite path and the account seed file path from the service's environment. Initialize the database, load the seeded accounts, and build the authenticated learner app with the deterministic workbench Planner and Tutor. The factory keeps these demo choices out of the reusable learner API and worker contracts.

The factory also injects the deterministic Assessment adapter so the local workflow can prepare and grade attempts without a live grading model.
