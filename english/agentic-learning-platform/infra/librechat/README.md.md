# How to run and verify either LibreChat demo

On a Linux setup with Docker Compose, Python, uv, systemd, and a signed-in Codex CLI, run bootstrap and the original provisioning script to bring up the original disposable assessment demo. That demo has its own state and uses fixed content and simple grading. Its assessment runs rotate through a small fixture task set until no fresh task is left.

Run the separate study provisioning script to attach the learner API to two private LibreChat agents. Use the existing demo account for learner A and the separately saved account for learner B. For either, open Learning Orchestrator (authenticated study). The agent uses a learner-specific server credential that lasts eight hours. Rerun provisioning to refresh it if an Action returns HTTP 401. Then retry in the same chat by course name, without entering a version or session ID. A learning chat uses a goal preview, a published roadmap, start-as-planned course entry, a teaching turn, and session resume with the same exercise. If a version already exists, read the active curriculum before new study.

Port 8001 serves the authenticated learner API with seeded sign-in for direct testing. Port 8000 remains the older prototype. Credentials and database state are local. The guide also gives the workflow test command, stopping instructions, and replacement points for development.

On a fresh course, try optional familiarity. The demo recognizes preconditions, abstraction, both, or neither. An unclear answer can trigger one focused follow-up. You can continue as planned at either prompt. Existing sessions retain their current activity. A skip changes instruction and can point to the normal assessment, without clearing course progression.

Finish the current assignment, then open the completion assessment. The learner gives an answer or an explicit blank for every item and confirms final submission. Leave one objective blank to check that only that objective is assigned for review and the next course remains locked. Finish review and pass a fresh verification to unlock the next course. The local Assessment worker uses seeded items and a deterministic rubric.

Ask the authenticated agent to retry a saved attempt after an interruption, report a question with a concrete reason, or abandon before submitting. It returns the current attempt, report reference, or saved study assignment respectively.

To exercise the switch in LibreChat, ask for a worked example while studying and then ask to continue. The second teaching turn uses the saved approach. Resume shows the strategy ID and exact outstanding exercise.

Answer a hinted exercise and try the fresh unaided task that follows. Confirm moving on, then reopen the course to verify the next saved objective. Explicitly set aside an unfinished exercise if desired. Confirm the finished assignment before assessment.

Preview a changed goal, confirm replacement, and read the active plan again. Request the earlier roadmap and inspect its saved attempt. An unsubmitted attempt closes as superseded. Submitted grading can finish in the earlier version. The demo Planner keeps the same seeded course layout.
