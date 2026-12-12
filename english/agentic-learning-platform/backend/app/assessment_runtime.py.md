# Assessment-enabled runtime: functional explanation

This is a separate application factory; the existing workbench entry point remains unchanged. It opens the configured SQLite database and seeded-account file, creates the existing workbench Planner and Tutor, and injects the new grounded Assessment worker into the authenticated learner API.

The worker's model endpoint, model name, API key, and timeout come from Assessment-specific environment variables. The timeout defaults to 150 seconds. The runtime configures the worker operation lease to exceed that timeout by ten seconds. The operator supplies a JSON material file. Each key is an exact objective statement; its value is a list of teaching-library material records. Lookup returns records only when their source IDs were requested. The Assessment worker further requires the complete source reference to match the objective and the excerpt to be nonempty.

The file does not automatically discover, verify, or approve university material. It also does not turn the workbench Planner or Tutor into completed model-backed workers. The operator needs a compatible model service and reviewed material before this runtime can exercise real model-backed assessment.

The material file rejects blank excerpts, incomplete provenance, non-HTTPS source links, and repeated source IDs for one objective. Those checks do not establish academic correctness or grant excerpt rights.
