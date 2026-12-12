# Assessment tests: functional explanation

The tests use an in-memory model double and synthetic approved material. They do not contact a real model service or evaluate educational effectiveness.

- The first test prepares a frozen assessment, grades it, and checks both results against the Orchestrator's existing validators. It confirms the grading input has no learner preferences.
- Another test submits a blank and an answer without required working, checking the result is not passed and the judgments are no response and partial.
- Failure tests reject missing grounding, malformed model output, repeated prompt fingerprints, unsupported exclusion kinds, and an attempt reference that does not match the snapshot. They check a timeout is retryable.
- The deterministic test checks that saved accepted-answer rules are used without a model call.
- The repository-level integration test publishes the seeded route, opens a course, confirms the assignment, prepares and submits the assessment through the real Orchestrator workflow, and checks course clearance, successor availability, and replay.
- The authenticated HTTP integration test exercises sign-in, publication, course entry, study confirmation, preparation and submission. It checks the public response does not expose the reference solution or scoring rules.
- Additional adversarial tests reject a fabricated source URL and direct answer disclosure. A mocked HTTP transport checks that rate limiting is retryable and does not expose upstream error details.

Additional regressions check that reasoning in the answer is accepted for rubric grading, that scoped coverage gaps are reported without accepting foreign objectives, and that the runtime operation lease exceeds the model timeout.

A further regression verifies that malformed generated preparation remains retryable under the same assessment attempt.

New regression cases cover close prompt rewording, public-only feedback, malformed grading retry using the same submission, material file validation, and reference-case category coverage.

Oversized prior prompts are rejected before a model call, keeping the local comparison bounded.
