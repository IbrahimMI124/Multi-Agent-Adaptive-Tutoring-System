# Assessment-enabled runtime: functional explanation

This is a separate application factory; the existing workbench entry point remains unchanged. It opens the configured SQLite database and seeded-account file, creates the existing workbench Planner and Tutor, and injects the new grounded Assessment worker into the authenticated learner API.

The worker's model endpoint, model name, API key, and timeout come from Assessment-specific environment variables. The timeout defaults to 150 seconds. The runtime configures the worker operation lease to exceed that timeout by ten seconds. The operator supplies a JSON material file. Each key is an exact objective statement; its value is a list of teaching-library material records. Lookup returns records only when their source IDs were requested. The Assessment worker further requires the complete source reference to match the objective and the excerpt to be nonempty.

The file does not automatically discover, verify, or approve university material. It also does not turn the workbench Planner or Tutor into completed model-backed workers. The operator needs a compatible model service and reviewed material before this runtime can exercise real model-backed assessment.

The material file rejects blank excerpts, incomplete provenance, non-HTTPS source links, and repeated source IDs for one objective. Those checks do not establish academic correctness or grant excerpt rights.

The runtime requires a review record by default; the operator supplies `ASSESSMENT_MATERIALS_REVIEW`. Before constructing the library, the runtime validates that the review record approves teaching materials, names a reviewer and review date, describes the checks, and matches the exact file digest. A supplied record is checked even without the requirement flag. For synthetic development only, setting `ASSESSMENT_REQUIRE_REVIEWED_MATERIALS=0` disables the requirement; the record does not prove review occurred. The record is an operator attestation, not independently verified identity, correctness, or permission.

The runtime hashes and parses the same in-memory bytes, avoiding a separate file read between validation and use. The enforcement setting accepts only `0` or `1`; another value stops startup instead of silently disabling enforcement.
