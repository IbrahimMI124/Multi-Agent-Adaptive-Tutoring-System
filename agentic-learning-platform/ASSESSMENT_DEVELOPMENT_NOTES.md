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
the raw prompts are not sent to the generation model. A conservative local screen rejects exact and close repeats using character, reordered-token and limited English alias overlap. The alias screen can reject different tasks and miss paraphrases. A prompt larger than 4,000 characters, a history larger than 20,000
characters and scenario/value/answer fingerprints that cannot be checked are
rejected rather than treated as verified. These are local limits, not proof of
semantic novelty. Invalid grading output can be retried using the same frozen
attempt. Feedback uses public success expectations and does not disclose private
rubric text or reference solutions.

## Run the model-backed API locally

This is a separate authenticated API, not the default LibreChat workbench or a production deployment. Planner and Tutor remain the workbench implementations. Install `backend/requirements-dev.txt`, set `PYTHONPATH=backend`, and supply a running OpenAI-compatible chat-completions endpoint and its model name and API key. Never commit these credentials.

For a disposable development example, choose a **new** directory whose parent already exists and run:

```bash
PYTHONPATH=backend python -m app.assessment_demo --directory /tmp/my-assessment-demo
```

The command refuses to overwrite an existing directory. It creates a private demo account and synthetic material for the seeded objectives, then prints the environment assignments and startup command. The generated excerpts are project-authored examples, not reviewed university excerpts or evidence of permission, and must not be used for real learners. The printed development command explicitly disables the runtime’s default review requirement. Read the `demo` account password from the private `accounts.json` file. Set `ASSESSMENT_BASE_URL`, `ASSESSMENT_MODEL`, and `ASSESSMENT_API_KEY` for your own endpoint, run the printed exports and launch command, and open `http://127.0.0.1:8002/docs`. Use `POST /auth/session` to sign in and follow the goal-preview, curriculum, session, finish-study and assessment endpoints. The browser keeps the session cookie. Start with a fresh directory if you want an independent synthetic run; don't delete an existing one unless you intentionally want to reset it.

For actual course material, replace the synthetic mapping with independently reviewed source material and set `ASSESSMENT_MATERIALS_REVIEW` as described in `validation/REVIEW_GUIDE.md`. The record is an operator attestation, not independent identity verification. Generated items and keys still need human review before high-stakes use. The API rejects directly repeated complete reference-solution text in all public presentation fields; this is not a guarantee against partial or paraphrased answer disclosure. A model-reported coverage gap is returned with a fixed safe message and scoped objective IDs, not arbitrary model text.
