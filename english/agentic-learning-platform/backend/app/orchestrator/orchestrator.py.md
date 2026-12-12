# How the Orchestrator runs and accepts a Tutor turn

A teaching session contains the learner context, active objective, study or review assignments, assignment revision, and selected strategy. It can also hold a pending exercise, remediation details, the current familiarity question, up to two issued question IDs, skipped instruction IDs, and a public familiarity note. An active objective and nonempty assignment must exist together. The Orchestrator receives a turn store and a Tutor. The store returns a claim with the frozen session and request, any saved result, and an optional durable claim token.

1. For a new reservation, check that an exercise answer names the exact pending exercise. Check that the active objective belongs to the current course and a saved study or review assignment. Give the turn an ID. Build the Tutor request with the objective, planned assignment, strategy, objective-scoped learner context, learner input, current exercise, remediation, and approved objective sources.
2. If the store returns a saved result, return it without contacting the Tutor. Otherwise call the Tutor and reparse its report using the teaching result contract. A timeout or malformed result becomes a retryable issue. Check that the report echoes the same request and references. Submit worker issues to the turn store without changing teaching state.
3. Validate a successful report against the assigned objective. Its exercise must belong to that objective. Its citations must use approved source IDs. Its recommended action must refer to that objective. Every observation must refer to this turn and objective and may refer only to the pending exercise from the request.
4. Form a transcript entry with the learner's input and the reply. Convert each observation to practice evidence with a stable ID tied to the turn. Keep the evidence kind, observation basis, and assistance level. Propose saving those records and the Tutor's returned pending exercise. The store decides whether the proposed update still applies and returns the accepted result or an issue.

The response's next action is advisory. A Tutor recommendation does not by itself change course progression.

The stored teaching session also tracks assessment readiness and whether the course has been completed.

After validating and appending the teaching report, examine the advisory and applicable difficulty evidence for a strategy switch. Propose saving the selected strategy and reason alongside the current exercise and objective summary. The existing turn reservation commits that update once. A late report cannot replace a newer accepted strategy.

Use current registered instructions for a new turn when a saved strategy version is older. A retry keeps its already frozen request. Persist upgrades when accepting the new turn. Attach the validated exercise reference to observations from an actual exercise answer and preserve the evidence references used to select a new strategy.

Track presented exercise IDs and normalized prompts, and preserve the unanswered exercise and its assistance history. A new exercise can be fresh only when its prompt is unused for that objective, and it must have a new ID. An offer to move on becomes a saved suggestion only after accepted independent, demonstrated work on that same fresh exercise with no recorded aid. The suggestion leaves the objective in place.

For a review turn, send the Tutor only the active missed objective and its saved objective-specific public guidance. For older sessions with no guidance map, use the original feedback for a single missed objective and a generic fallback for multiple missed objectives.
