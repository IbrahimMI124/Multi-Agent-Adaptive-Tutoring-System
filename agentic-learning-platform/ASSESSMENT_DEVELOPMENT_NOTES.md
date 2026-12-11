# Model-backed Assessment development

The separate `app.assessment_runtime:create_app` entry point injects the new
Assessment worker into the existing authenticated learner API. Existing entry
points remain unchanged. The Planner and Tutor in this entry point remain the
workbench implementations.

Set `LEARNER_DB`, `LEARNER_ACCOUNTS`, `ASSESSMENT_BASE_URL`,
`ASSESSMENT_MODEL`, `ASSESSMENT_API_KEY`, and `ASSESSMENT_MATERIALS`; optionally
set `ASSESSMENT_TIMEOUT_SECONDS` (default 20; must be less than the 30-second operation lease). The material file is a JSON
object mapping the exact objective statement to a list of `Material` records:
each requires a `source` matching the published objective's source reference
and a nonempty `permitted_excerpt`. An operator must check the source,
relevance, and permission before providing that file. Missing material blocks
preparation. No learner profile is used for scoring.

The system validates structure, exact source and excerpt membership, and exact
prompt repetition. This does not establish academic correctness, prevent all
semantic repeats, or verify generated keys. Human-reviewed evaluation of
items and open-response grades is necessary before reliance by learners.
