# What is frozen and what makes a worker result valid

Policy v1 specifies required coverage, explicit blanks, required reasoning, outcome aggregation, fresh verification, and private keys. Stored attempts distinguish preparing, open, grading, graded, failed, and abandoned. A completion series stores its policy and accepted demonstrated objectives. Only targeted checks supply a caller-selected scope, with a nonempty list of distinct objectives.

Preparation must match the reserved attempt, course, version, purpose, scope, and policy. Items must avoid excluded IDs and normalized prompts. They need a reference solution, and required criteria for objectives requiring reasoning must evaluate reasoning.

A grade needs exactly one judgment for each saved criterion, linked to its own item and objective. An explicit blank is no response. For a rubric, reasoning can be supplied in the answer or the working. For other methods, missing separate required working cannot be marked fully met. From required judgments, reconstruct the exact objective status, evidence references, item count, and formats. Unscorable means inconclusive for that objective, all criteria met means demonstrated, some met means partial, and otherwise the outcome is not demonstrated. Reconstruct the overall outcome with failure taking precedence over inconclusive. Reject reports that disagree with those results.

An issue report requires an item ID and nonblank reason. Its receipt identifies the report, attempt, and item and records that review is pending.

Require each judgment’s answer reference to equal the criterion's associated item ID within the frozen submission, including for a blank. Reject evidence pointing at a different response.

The validation of no-response judgments uses both answer and working: either field containing text means the item is not blank.

Preparation acceptance rejects blank public item fields and direct complete reference-solution disclosure. Grade acceptance requires nonblank reason, feedback, judgment rationales and evidence bases; it also rejects a directly copied complete reference solution in learner-visible feedback or evidence. This exact-text check cannot detect partial or paraphrased disclosure.
