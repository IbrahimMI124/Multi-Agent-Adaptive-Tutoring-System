# How the course study slice is verified

Each scenario creates a temporary SQLite file and publishes the two-course fixture for one learner.

1. **Resume after restart.** Try the locked course and check that its predecessor is reported. Another learner cannot open the owned route. Open Interface Contracts and check the mandatory assignment, first objective, and guided-practice strategy. Start a Tutor turn and save its exercise. Open a new repository against the same database. Resume by session ID and reopen the course with a new request ID. Both return the same current session, including the assignment revision, strategy, reply, and exact pending exercise. The original entry request replays its original response. Replaying the first turn makes no Tutor call. A wrong exercise, a different learner, and a request ID reused across actions are rejected. Answer the saved exercise and verify that the hinted observation is stored with the correct turn reference.
2. **Competing opens.** Start two open requests for the same learner, course, and version. Both must return the same session. Check SQLite directly for exactly one row.
3. **Late Tutor result.** Pause one Tutor call while a different turn updates the same session. The delayed result returns a terminal conflict and cannot replace the accepted exercise. Replaying the delayed request returns its saved conflict without another worker call.
4. **Tutor timeout.** Cause the first worker call to time out. The issue is retryable and reopening the database shows the original study session intact. Retry against a healthy Tutor. It receives exactly the same worker request and can complete the turn.

Request a worked example and confirm the requesting turn used the old instructions. Reopen SQLite and use the saved instructions on the next turn. Keep the exercise identity and record worked-example help on the answer. Switch again to guided questioning. Verify a late turn cannot replace the winning turn’s exercise or strategy. Separately, reach 12 accepted turns and check that the next Tutor receives the persisted summary instead of the covered dialogue.

Check that the saved worked-example instructions include the expected version 2 guidance when a switched session resumes.
