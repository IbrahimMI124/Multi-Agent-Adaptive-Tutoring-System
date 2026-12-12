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

## Reference grading evaluation

`validation/assessment_reference_cases.json` contains provisional annotated
responses for the seeded interface-contract scenario. They require independent
subject-matter review; they are not evidence of educational effectiveness. Set
the same `ASSESSMENT_BASE_URL`, `ASSESSMENT_MODEL` and `ASSESSMENT_API_KEY` as
the runtime, then run from this directory:

```bash
PYTHONPATH=backend python validation/evaluate_assessment.py --repeats 2 --output /tmp/assessment-evaluation.json
```

The report compares each judgment with its provisional annotation and records
issues without storing credentials. Check disagreements before claiming grading
reliability. The source mapping file must contain HTTPS references, title,
institution, source IDs, and nonempty permitted excerpts. Duplicate source IDs
for one objective are rejected. This is structural validation, not source
approval or a check of excerpt permissions.

Previously seen prompts for the assessed objectives are passed from the Orchestrator for local screening;
the raw prompts are not sent to the generation model. A conservative lexical similarity screen rejects exact and close
repeats at 0.90 normalized character similarity. A prompt larger than 4,000 characters, a history larger than 20,000
characters and scenario/value/answer fingerprints that cannot be checked are
rejected rather than treated as verified. These are local limits, not proof of
semantic novelty. Invalid grading output can be retried using the same frozen
attempt. Feedback uses public success expectations and does not disclose private
rubric text or reference solutions.
