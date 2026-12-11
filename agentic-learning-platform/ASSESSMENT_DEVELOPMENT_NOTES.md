# Model-backed Assessment development

The separate `app.assessment_runtime:create_app` entry point injects the new
Assessment worker into the existing authenticated learner API. Existing entry
points remain unchanged. The Planner and Tutor in this entry point remain the
workbench implementations.

Set `LEARNER_DB`, `LEARNER_ACCOUNTS`, `ASSESSMENT_BASE_URL`,
`ASSESSMENT_MODEL`, `ASSESSMENT_API_KEY`, and `ASSESSMENT_MATERIALS`; optionally
set `ASSESSMENT_TIMEOUT_SECONDS` (default 150; the runtime reserves a lease ten seconds longer than the configured timeout). The material file is a JSON
object mapping the exact objective statement to a list of `Material` records:
each requires a `source` matching the published objective's source reference
and a nonempty `permitted_excerpt`. An operator must check the source,
relevance, and permission before providing that file. Missing material blocks
preparation. No learner profile is used for scoring.

The system validates structure, exact source and excerpt membership, and exact
prompt repetition. This does not establish academic correctness, prevent all
semantic repeats, or verify generated keys. Human-reviewed evaluation of
items and open-response grades is necessary before reliance by learners.

The preparation instruction names the supported rubric method and the worker
records its own version in each saved snapshot. When approved material is
insufficient, the worker can return a scoped grounding issue. Rubric scoring
evaluates reasoning in both the answer and working. Deterministic checks
that cannot assess that reasoning require separate working. These rules need
validation on real course material and human-reviewed responses.
