# How the in-memory Tutor store behaves in isolated tests

Keep a single learner's session under its learner and session ID. For each new learner and request ID, save the starting session and the worker request. An unknown owner or session cannot be read. Reusing the request ID for another session or with a different learner input fails. Otherwise return the same frozen request and any saved result.

On finish, replay an existing terminal result first. Return a retryable issue without saving a result. Before saving any other result, require the current session to equal the starting session. If it changed, reject the write. If the call supplied an updated session, save it with the terminal result. This double keeps state in memory for one test process.
