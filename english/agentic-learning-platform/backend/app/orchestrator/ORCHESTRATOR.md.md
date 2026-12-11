# What the Orchestrator implementation guide tells the team

Start with the project-level Orchestrator specification and the learner workflow document. The workbench already includes a teaching harness with a fixture Tutor and an in-memory turn store.

The new curriculum slice is a separate entry point. Supply an authenticated learner identity, a repository, and a Planner. The workflow previews goals, publishes the first route, and reads a saved version. The repository runs a short reservation transaction, the Planner runs outside it, and a final short transaction accepts the result. Set a timeout in the Planner adapter. The reservation deadline prevents expired work from changing records and controls when a retry is possible.

The initial roadmap shows all syllabi and lists outstanding prerequisites. Course entry now supports starting as planned. A SQLite study repository creates one session per learner, version, and course, and can restore it with the assignment, selected strategy, transcript, and pending exercise. A new open request or a resume reads current state. An exact replay returns the original response. The same repository saves the accepted Tutor turn and rejects results that would overwrite a newer session. Optional familiarity can now save questions and apply evidence-supported changes to instruction. Progress changes and replan remain. The old workbench routes still serve the LibreChat demo.

With the development requirements installed, run the curriculum workflow test file from the Python project directory.

The authenticated learner app now exposes the implemented curriculum and study flows through ownership-checked routes and learner-facing response views. The workbench uses deterministic Planner and Tutor adapters. Separate private LibreChat study agents call these routes through their seeded learner credentials.

The optional check allows at most one follow-up after the first question. Learners can end it at either prompt. Skip decisions affect instruction only. If all required instruction is skipped, the next action is the normal completion assessment. This slice does not implement creating the attempt.

The implemented assessment slice confirms readiness, stores attempts and final submissions, returns owned public views, and applies reviewed evidence to progression. The recovery workflow retries the saved preparation or submission, closes unsubmitted attempts, and tracks item reports. The workbench accepts supported strategy suggestions, sends the saved strategy on later turns, and refreshes private objective summaries by cursor. Objective navigation is implemented. Replanning is implemented. Worker integration follows.

The teaching and assessment decisions now have a linked research basis. A switch for difficulty requires a submitted exercise in the cited evidence. Learner-facing results disclose one-item coverage, and each accepted grade traces to the correct response.

The learner can now move through assigned objectives. After assisted work, offer a fresh unaided attempt before suggesting an advance. The learner confirms the move. Keep the current exercise until it is answered or set aside explicitly. Save the next objective in assignment order, and use the existing finish-study and assessment steps after instruction. Verify normal study and remediation, exact resume, and protection against repeated or stale advances. Course clearance depends on eligible assessment evidence.

Replan snapshots the request, validates the goal and replacement syllabus, and activates the next version only if the source is still active. Supersession and publication are atomic. The learner can use the active route for new study and open old sessions and results for history.
