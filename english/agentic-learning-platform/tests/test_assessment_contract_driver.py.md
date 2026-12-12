# Assessment contract and stub driver tests

The suite drives an authenticated Assessment with recording Assessment and Tutor stubs. It checks a mixed grade, scoped remediation, saved objective guidance, Tutor practice in verification exclusions, prior prompt and answer privacy, course unlock, replay and unauthorized access. It verifies legacy review fallback. A matrix mutates preparation and grade reports to check references, policies, required fields, evidence, direct key disclosure, and progression rejection. Additional cases simulate model HTTP errors, malformed replies, timeouts, connection failures, teaching-library I/O failures, and exception redaction. These are synthetic software checks, not live-model or educational-quality evaluations.

Two additional cases verify that shared-item review guidance excludes another objective’s public expectation, with and without a complete mapping.

Additional tests check single-objective public-feedback reuse, fallback for altered feedback, and conservative handling of a shared question.
