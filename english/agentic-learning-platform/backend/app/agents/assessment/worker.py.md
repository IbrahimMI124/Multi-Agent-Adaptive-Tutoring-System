# Assessment worker: functional explanation

The worker has no database or direct progression access. The Orchestrator calls it with a request identifier and references. Every response copies those identifiers and contains either a result or an issue.

## Prepare an assessment

1. Check that the attempt ID, curriculum version, and course ID exist and that the course matches the supplied syllabus. Reject unsupported scenario, value, or answer fingerprint exclusions: this worker can check exact prompt fingerprints, but cannot claim to enforce those other exclusions.
2. For each objective in the requested scope, look up its sources in the injected teaching library. A usable record must exactly match a source in the published objective and contain a nonempty permitted excerpt. Missing coverage blocks the objective; an unavailable library returns a retryable issue.
3. Send the model the scope, saved policy, objective definitions, approved materials, exclusions, and optional selection context. The instruction asks for objective-aligned tasks, private criteria, and a reference solution, requires the exact `rubric` method, and says to treat supplied content as data. The model can return an objective-scoped coverage gap instead of inventing material. The worker records its own instruction version in the snapshot.
4. Parse the returned result using the existing `Prepared` contract. Its public presentation must match the items in the private snapshot. The snapshot must reference the original attempt, course, version, scope, and policy. Existing contract validation requires unique IDs and at least one required criterion per scoped objective.
5. Check for duplicate or excluded prompt fingerprints, missing instruction versions, blank item fields, and a reference solution repeated directly in the public prompt, instructions, or expectations. Check that each item cites only exact approved sources and excerpts. Each criterion must have scoring rules, use a supported method, and require reasoning if its objective requires it.
6. Return the prepared snapshot and presentation. Invalid generated preparations are rejected with a retryable issue; safe validation reasons do not expose private generated content. Timeouts and unavailable model endpoints also produce issues. The same saved attempt can be retried. The Orchestrator decides what to store and present.

## Grade a submission

1. Revalidate the saved snapshot and check its attempt, course, and version against the request. Require exactly one answer or explicit blank for every saved item.
2. When both answer and working are empty, produce `no_response` without asking the model. For a `deterministic` criterion, compare the normalized answer to its saved `accepted:` rules. If a correct answer requires working but has none, mark it partial.
3. For a `rubric` criterion with an answer, send the saved item, criterion, and that answer to the model. The model does not receive learner preferences, prior evidence, or profile information. Require one uniquely referenced judgment per requested criterion, a matching item and objective, a nonblank rationale, and an appropriate outcome. For rubric criteria, allow required reasoning in the answer or working. Missing reasoning still prevents a `met` judgment; the model must evaluate it against the rubric.
4. Aggregate required judgments for each objective. An unscorable judgment makes the objective inconclusive; all met means demonstrated; some met or partial means partial; otherwise it is not demonstrated. Include the criterion references, number of items, and response formats.
5. Derive the attempt outcome: any partial or not-demonstrated objective means not passed; otherwise an inconclusive objective means inconclusive; otherwise it passes. For each item with an unresolved required judgment, identify its objective and question and use fixed guidance specific to blank, unreadable, partially met, or not met responses. Include only the item’s public success expectations; do not insert private keys, rules, or model rationales. The Orchestrator validates and persists the result and decides whether the course is complete.

Exact fingerprint comparison does not establish semantic novelty. A matching source does not prove the model-generated key or its grading judgment is correct. These need independent educational review and evaluation; the code does not claim that they have occurred.

Before accepting a new question, the worker compares it with previously shown prompt text after normalization. A similarity score of at least 0.90 is rejected. A history exceeding 20,000 characters, or scenario/value/answer fingerprints the worker cannot check, produces a novelty issue rather than a claim of freshness. This is a local lexical screen, not a guarantee against semantic repetition. If grading output is malformed, the same frozen attempt remains retryable. Feedback uses only public success expectations, with a next-step instruction; private scoring rules, solutions and model rationales are not inserted.

Earlier prompt text is used only for the local comparison; it is excluded from the generation model input.

The same normalized similarity comparison also rejects near-duplicate prompts within a newly generated batch, before the batch is accepted. This remains a lexical heuristic and can reject a legitimately different task or miss semantic paraphrases.

The local freshness screen normalizes Unicode compatibility characters and, for prompts with at least eight tokens, also rejects reordered prompts with at least 0.95 token-multiset overlap. The existing character threshold is 0.90. These are engineering heuristics, not proof of semantic novelty. Feedback selects only expectations mapped to unresolved required criteria when all have mappings; otherwise it falls back to all public expectations for that item. Private rationales and keys are never inserted. A submission is blank only when both answer and working are blank; rubric grading receives a working-only response.

The grading instruction explicitly says that working-only responses are nonblank, that the working must be evaluated, and that the model must not emit no-response for a nonblank submission. Invalid model judgments are still rejected and remain retryable.

Each model judgment must return the saved item ID as `answer_ref`, even when the learner wrote only in working. The instruction now states this explicitly; a mismatched reference is rejected.

Newly prepared snapshots record preparation instruction version `grounded-assessment-preparation-v2` after the prompt change. Existing snapshots keep their original saved versions.

Before accepting a presentation, compare each sufficiently long complete reference solution with all public item text and top-level instructions, including text of other items. This only detects direct disclosure, not paraphrases or fragments. Return a fixed safe message for a model-reported coverage gap, preserving only validated objective IDs; do not show arbitrary model text.

Feedback normalizes the punctuation of public expectations so a sentence already ending in punctuation does not receive an extra full stop.

A limited English alias set also compares unique normalized concept words locally. It requires at least four concept words on each side and 0.88 overlap. This was tuned using one synthetic example and can miss paraphrases or reject distinct tasks; prior prompts remain local and no semantic guarantee is made.

Teaching-library timeouts and operating-system I/O errors produce a retryable grounding issue without exposing the exception. A model-unavailable issue preserves retryability but does not expose model exception text.

The worker delegates its unchanged public-feedback formatting to the shared Assessment public-feedback renderer.
