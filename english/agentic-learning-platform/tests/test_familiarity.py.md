# How the optional familiarity policy is verified

The tests publish the two-course fixture to temporary SQLite and run a deterministic Planner.

1. Request familiarity and verify that teaching is blocked while the question is pending. Reopen the database and recover the exact question. Report familiarity with preconditions. Replaying the answer calls no worker again. The saved evidence is self-report. Only abstraction remains assigned, its first Tutor exercise is about abstraction, and Architecture Choices stays locked.
2. Give an ambiguous answer. The Planner can ask one focused follow-up. Sending an answer to the now-old question fails. The second answer completes the check and the Planner observed budgets of two, one, then zero.
3. Quit the check at either prompt. No additional Planner call runs. The original assignment and revision are restored and any earlier self-report remains saved.
4. Propose a third question or a skip that cites missing evidence. Study falls back to the original required assignment.
5. Pause a Planner callback while the learner chooses to continue as planned. The late answer cannot overwrite this choice or append evidence to it.
