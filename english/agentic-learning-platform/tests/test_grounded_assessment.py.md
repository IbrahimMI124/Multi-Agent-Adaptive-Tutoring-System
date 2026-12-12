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

Further tests distinguish fixed public feedback for blank, unscorable, partial, and incorrect answers and check private rationales and keys are absent. Review-record tests check exact file and purpose binding and reject missing reviewer, notes, date, or approval. A runtime test checks that the required-review mode refuses to start without a record.

A further test rejects near-duplicate questions returned in the same generation batch.

The runtime is also exercised with a valid matching attestation, a changed material file, and an invalid enforcement setting.

Additional tests cover reordered and unrelated prompts, criterion-specific public expectations, invalid mappings, and a working-only rubric response accepted by the Orchestrator validator.

Additional cases check that mixed mapped and unmapped criteria fall back to all public expectations without exposing rationale, and that the workbench does not call a working-only submission blank.

A compatibility test restores a snapshot saved before criterion-to-expectation mappings existed and confirms its mappings default to empty.

A reference-evaluation test confirms the report records the digest of the dataset it evaluated.

Additional cases reject a direct key placed in top-level instructions or another question, and verify that a coverage-gap response does not expose untrusted model text.

A test checks that the runtime now rejects startup without a review record by default.

The suite tests a limited local alias paraphrase and an unrelated task.
