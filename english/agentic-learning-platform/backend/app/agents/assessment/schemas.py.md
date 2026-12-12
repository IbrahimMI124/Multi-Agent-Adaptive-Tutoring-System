# Assessment worker data contracts

Preparation binds a purpose and scope to the syllabus and saved policy. It carries prompt and task exclusions and optional selection context. Completion requires every mandatory objective. A targeted check has an explicit scope and no series. Completion and verification require a series. A prompt fingerprint lowercases the text, collapses whitespace, and hashes it so both worker and Curator can compare prompts.

Keep the ordered public presentation and the private grading snapshot separate. Require unique items and criteria and a required criterion for every in-scope objective. The snapshot holds reference solutions, scoring rules, and permitted sources. Grading accepts exactly one answer or explicit blank for every saved item. It returns linked criterion judgments, objective evidence, and the attempt outcome with feedback. Both worker actions use the standard request and result envelopes.

The exclusion record may now include the text of earlier shown prompts as well as their fingerprints. It contains task wording, not learner answers.

A criterion may optionally contain unique zero-based indexes into its own public success expectations. Snapshot validation rejects negative, out-of-range, and duplicate indexes. An absent or empty mapping remains valid for older snapshots.
