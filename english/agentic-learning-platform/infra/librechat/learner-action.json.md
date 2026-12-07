# Which operations the private study agent can call

Tools target the learner API at its internal Docker address. The seven tools preview a goal, publish an initial curriculum, read a saved roadmap, open an owned available course with the planned assignment or familiarity, resume by session ID, respond to a familiarity question, and teach a turn. Reads identify a version or session. Mutations require a request ID. Publication references the accepted preview, and an exercise answer references the exact pending exercise. A teaching turn specifies whether it starts instruction, sends a message, or answers an exercise.

Sign-in and sign-out are outside the tool list. Credentials and learner ID are absent from model-facing parameters. LibreChat sends the stored credential as an Authorization header.

To respond to familiarity, submit the exact question ID and learner's unmodified answer. To quit the check, use continue-as-planned without the question or answer fields.
