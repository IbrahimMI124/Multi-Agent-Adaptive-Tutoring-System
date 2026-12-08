# Which operations the private study agent can call

Tools target the learner API at its internal Docker address. The original seven tools preview a goal, publish an initial curriculum, read a saved roadmap, open an owned available course with the planned assignment or familiarity, resume by session ID, respond to a familiarity question, and teach a turn. Reads identify a version or session. Mutations require a request ID. Publication references the accepted preview, and an exercise answer references the exact pending exercise. A teaching turn specifies whether it starts instruction, sends a message, or answers an exercise.

Sign-in and sign-out are outside the tool list. Credentials and learner ID are absent from model-facing parameters. LibreChat sends the stored credential as an Authorization header.

To respond to familiarity, submit the exact question ID and learner's unmodified answer. To quit the check, use continue-as-planned without the question or answer fields.

Four assessment tools confirm a saved assignment revision, start an attempt, read it by ID, and submit exact learner answers or blanks. Targeted scope is a list of assigned mandatory objective IDs. Each submission includes one answer entry per item, with optional reasoning and an explicit blank marker. Confirming, starting, and submitting require request IDs.

Three recovery tools accept a saved attempt ID and a new action request ID. Retry recovers the frozen operation on the server. Abandon returns the closed attempt and restored study. Report also takes the exact item ID and learner’s reason.

The teaching tool uses different_approach only when the learner explicitly asks for another teaching approach.

The objective-advance tool takes a session ID, request ID, saved revision, and exact active objective ID. It accepts a pending exercise ID when the learner explicitly wants to set it aside and returns the saved next study action.

One read finds the active curriculum without a version argument. The historical read accepts an exact version. The replan mutation names the expected active version and includes a request ID, reason, and optional accepted preview ID for a changed goal.
