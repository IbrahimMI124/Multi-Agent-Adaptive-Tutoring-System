# Real-model assessment review: plain English

The team tested the Assessment worker with a real signed-in model, a temporary learner and database, and material based on the seeded MIT software-specifications reading. The material was assembled for this test and has not been formally admitted to the teaching library.

The original preparation timed out at 20 seconds. With more time, the model sometimes returned a scoring-method name the application did not allow and omitted an instruction version. A complete answer was also marked partial merely because the separate working box was empty. The development branch now sets an appropriate worker lease, instructs the model about the expected method, sets the version itself, allows a scoped coverage gap, and allows rubric reasoning in the answer or the working. If a generated preparation is invalid, the learner can retry the same attempt.

After the fixes, a model-generated assessment was opened and passed through the authenticated API. A separate attempt failed one objective, left the next course locked, assigned that objective for review, then prepared a different verification question for just that objective. A correct verification combined with the earlier evidence and unlocked the next course. These were disposable state-transition tests, not a study with actual learners.

The separate answer probes covered correct, partial, wrong, blank, alternative wording, unreadable text, and an attempted instruction injection. Each was tried once. The full automated suite passed 79 tests. These results do not prove that generated questions or grading are always correct: keys and judgments still need expert review, feedback is generic, and exact prompt matching cannot guarantee semantic freshness.

The actual Assessment runtime factory was also started with temporary configuration and opened a one-question targeted check using the real model. That separate targeted check was not submitted.
