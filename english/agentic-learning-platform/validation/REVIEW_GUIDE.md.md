# Review guide

Ask an independent subject-matter reviewer to inspect each reference case, key and rubric, including alternate, incomplete and adversarial answers, and resolve disagreements. Ask a course reviewer to verify source relevance, the precise excerpt, attribution and permission. Review generated items and private keys before high-stakes use.

After review, store an external JSON approval containing purpose, approved decision, reviewer, ISO review date, notes and the SHA-256 of the exact file. Reapprove after any byte changes. The runtime requires the material record by default; pass the reference record to the evaluation tool when available. The validation checks the attestation and file binding, not identity, actual review, correctness or educational effectiveness. Only synthetic development should explicitly disable enforcement with `ASSESSMENT_REQUIRE_REVIEWED_MATERIALS=0`.
