# How course sessions and Tutor turns are saved

The study repository shares the request ledger and SQLite transactions used by curriculum publication. It reads plans and sessions under the learner ID supplied by the caller.

## Open and resume

1. Reserve the open request using the learner, request ID, version, and course. For a new reservation, look up that learner's active plan and pass it to the study workflow to construct a proposed session. Freeze the proposal, including its generated ID. A changed action or changed input for the same request ID is a conflict.
2. In the commit transaction, check that the plan is still active. Look for an existing session for this learner, version, and course. If one exists, return its current state. Otherwise insert the frozen proposal. Save the returned session as the open operation's result in the same transaction.
3. Replaying that exact request returns its original result. Resuming by session ID or reopening with a new request ID returns the current session. Reading by session ID always checks ownership.

## Reserve and accept a teaching turn

1. Reserve a turn using the session ID and exact learner input. For a new turn, read the owned session, confirm that its curriculum is active, and ask the teaching Orchestrator to construct the worker request. Freeze the starting session and that request together. An invalid exercise reference stops the reservation before any Tutor call.
2. On replay, return a saved report directly. An unfinished retry after lease expiry reuses the frozen request, including its turn ID and context. Worker calls run outside the transaction.
3. To accept a reply, check the claim token and deadline and read the current session. If the session changed or the plan is no longer active, save a terminal issue instead of writing teaching state. A retryable worker issue releases the claim with no session change or terminal result.
4. For an accepted reply, write the updated session and the result together. A nonretryable worker issue is saved without a session update. Subsequent retries replay the stored terminal result.

## Familiarity persistence

Opening with familiarity freezes the proposed initial session before the Planner runs. If a saved session already exists, restore it without asking a new question. If competing requests open the same course, use the session that committed first. Keep the historical start-as-planned request fingerprint so old open operations still replay.

For a reply or continue choice, reserve the owned active session with the exact input and freeze its starting snapshot. Apply only while that session still matches and its plan is active. The updated session or terminal issue is saved on the operation, so replay is safe and a late answer cannot replace another choice. Do not accept a new Tutor turn while a familiarity question is pending or all required instruction has been skipped.

Study entry uses completed predecessor IDs read inside the reservation. An active assessment blocks new Tutor turns and a result that arrives after assessment begins. For an owned session, expose its active attempt ID so the learner can resume the saved presentation.

Advance in one transaction. Resolve the owned session and active curriculum, block changes while an assessment is active, apply the Orchestrator’s transition, and record that result under the request ID. Replay of the same confirmation reads the saved result. A turn arriving after navigation is checked against its earlier session state.

Read the saved session’s active-version flag and its historical attempt IDs newest first. Report a pending attempt when applicable, including submitted grading that remains open under a historical version.
