# How the Orchestrator runs assessment and progression

Confirm study against the saved assignment revision and owned, active study session. Reject confirmation while familiarity or another assessment is pending. Confirmation saves readiness through the same request ledger as other learner actions. A session with every instruction objective skipped can proceed directly.

For a new attempt, require no other active attempt under the learner's version. Require readiness for completion or verification. For completion, use every mandatory objective. During study, accept an explicit targeted check scoped to currently assigned mandatory objectives. For verification, require a previously graded completion attempt and use only that series' remaining objectives. Completion and verification share a frozen policy and series ID. Exclude previously presented assessment tasks and prompts from accepted Tutor exercises. Allocate the owned attempt in preparing state and freeze the worker request before calling the engine.

Validate the submitted preparation against the reserved attempt, scope, schema, policy, and freshness constraints. Save its public presentation and private snapshot, then mark the attempt open. Timeouts preserve the preparing record and allow the same request to be retried. Terminal worker failures leave a record of the failed attempt.

To submit, require the owned open attempt and one answer or explicit blank for every exact item. Sort by item ID so answer order does not change request identity. Freeze those answers and the snapshot, mark the attempt grading, then invoke the engine. Validate the response against the fixed inputs and grading policy. Timeouts preserve the attempt and frozen inputs for retry.

Accept a valid grade, the evidence, and all progression changes in one transaction. A targeted check appends evidence and leaves clearance unchanged. Completion and verification retain demonstrated objectives in that same series. Reassign only outstanding mandatory objectives for review and require confirmation before another verification. When every mandatory objective is demonstrated, record scoped course completion. All effects are applied once through the operation ledger. The roadmap reads those completions to decide which successors are available.

An explicit retry request binds to the original operation for the attempt’s current stage. If that operation can be reclaimed, call the same preparation or grading path with its frozen inputs. A retry while the original lease is active returns the saved pending state. A replay that was bound to preparation cannot grade a subsequent submission. Abandon an owned preparing or open attempt, clear study readiness, preserve the assignment and exercise, and record abandonment so a late report cannot reopen the attempt. For an issue report, verify the item appears in the saved presentation and store the reason and receipt together.

Clearing the final active objective leaves the assignment saved. Completion or verification starts only after finish-study confirmation in that state. The earlier all-skipped case goes directly to completion assessment. A new assessment review assignment clears the prior pending exercise and suggestion.

A replay of preparation for a superseded open attempt returns its current terminal state. Previously submitted grading uses the frozen inputs and applies its grade to the original version, including any retry after a replacement.

When preparing an assessment, the Orchestrator sends previously presented assessment and Tutor exercise prompts as well as their IDs and fingerprints. It does not send learner answers for novelty checking.

The prior prompts are limited to items and exercises associated with objectives in the new attempt’s scope.

When objectives remain after completion, save objective-specific review guidance derived from each objective’s fixed evidence and public success expectations, alongside the original learner-facing feedback. Clear the saved mapping when the course completes.

When a question covers several objectives, scoped review guidance uses only expectation indexes mapped to the active objective. If the mapping is incomplete, it omits that shared question’s expectations instead of guessing. A single-objective item can fall back to its public expectations.

When exactly one objective remains, the Orchestrator reuses the original learner feedback only if no item is shared between objectives, every unresolved judgment belongs to that objective, and the feedback exactly matches the deterministic public-feedback renderer. Otherwise it uses the previously described scoped guidance. Multi-objective review continues to use scoped guidance.
