# Reference-case evaluation

Read the local provisional cases, construct a fixed snapshot, and call the configured model-backed Assessment worker for each case and requested repeat. Record the expected and actual judgments, any issues, and an aggregate match count in a user-selected JSON file. Credentials are read from environment variables and are not written to the report. A match does not prove educational effectiveness or independent review.

A case selector can repeat one case when investigating disagreement. The report also identifies the configured model.

An optional `--review` argument requires an approved, digest-matched reference-case review record; the output then reports operator-attested review. Without it, the original provisional status remains.

The reference evaluator verifies and parses the same file bytes.

Each new evaluation report includes the SHA-256 digest of the exact reference bytes used, allowing later checks against that case set.
