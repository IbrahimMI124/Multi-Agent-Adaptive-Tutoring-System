# Real-model assessment review: plain English

The team tested the Assessment worker with a real signed-in model, a temporary learner and database, and material based on the seeded MIT software-specifications reading. The material was assembled for this test and has not been formally admitted to the teaching library.

The original preparation timed out at 20 seconds. With more time, the model sometimes returned a scoring-method name the application did not allow and omitted an instruction version. A complete answer was also marked partial merely because the separate working box was empty. The development branch now sets an appropriate worker lease, instructs the model about the expected method, sets the version itself, allows a scoped coverage gap, and allows rubric reasoning in the answer or the working. If a generated preparation is invalid, the learner can retry the same attempt.

After the fixes, a model-generated assessment was opened and passed through the authenticated API. A separate attempt failed one objective, left the next course locked, assigned that objective for review, then prepared a different verification question for just that objective. A correct verification combined with the earlier evidence and unlocked the next course. These were disposable state-transition tests, not a study with actual learners.

The separate answer probes covered correct, partial, wrong, blank, alternative wording, unreadable text, and an attempted instruction injection. Each was tried once. The full automated suite passed 79 tests. These results do not prove that generated questions or grading are always correct: keys and judgments still need expert review, feedback is generic, and exact prompt matching cannot guarantee semantic freshness.

The actual Assessment runtime factory was also started with temporary configuration and opened a one-question targeted check using the real model. That separate targeted check was not submitted.

A later repeated test used eight provisional reference examples. Fifteen of sixteen initial judgments matched; one response was structurally invalid and retryable. Four later independent calls of that same case matched. The original saved-operation retry was tested separately with a controlled failure, not demonstrated by those later model calls. These examples still need independent subject-matter review.

One later real-model freshness preparation passed the local lexical screen and returned a different scenario. Its temporary material was a test paraphrase, not an admitted excerpt. One example cannot prove semantic freshness.

After the later Assessment changes, the expanded automated suite passed 90 tests. This checks the implemented scenarios but does not establish that the model grades all answers correctly.

A later disposable probe injected invalid output on the first grading call, then called the real model on retry. It observed the same saved attempt, answers and model input and a successfully graded result. The initial failure was simulated, and this one result does not establish accuracy or a reliability rate. File-bound operator review records are available, but no independent review or rights clearance has been claimed. Near-duplicate generated questions are screened locally; semantic, scenario, value and answer freshness remain unproven.

In the initial expanded real-model cases, both missing-reasoning and missing-removal trials matched twice each, while four working-only trials yielded three invalid outputs and a timeout. A synthetic diagnostic showed the model returning `working` instead of the required item ID for `answer_ref`. The updated instruction explicitly names the correct reference. This does not guarantee model compliance; the original failures are retained.

A broader follow-up matched 22 of 24 provisional outcomes, including three blanks handled locally; the two remaining model calls timed out. After explicitly requiring item ID as the answer reference, four targeted working-only trials matched their provisional outcomes. Neither small run proves reliability or independently reviews the answer labels.

The runtime now requires a material review record by default. Only synthetic development explicitly disables that requirement; an operator attestation is not proof that independent review occurred.

A subsequent synthetic end-to-end run used the actual Assessment API and real model: a partial and a blank led to review, the API was restarted in explicit synthetic-development mode, verification passed, the next course unlocked, submission replay was identical, and an unauthenticated attempt read returned 401. Review was confirmed without a Tutor lesson. This single run does not establish grading accuracy, semantic freshness or educational effectiveness.

The expanded provisional freshness set matched 8 of 11 labels: one additional paraphrase was missed and two examples labeled distinct were rejected. The alias rule was tuned on a sample case; this is not an independent assessment.
