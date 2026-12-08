# How owned assessment records are stored

Read attempts by learner and attempt ID. A missing or foreign attempt returns the same unavailable issue. Insert, update and parse attempt rows with their indexed lifecycle state and typed private state. Save or read one completion series per learner, curriculum version, and course. Use that same scope to read past attempts for freshness and add completion without duplicates. Study reads and updates use their existing owned session records. The caller's transaction groups these operations with accepting the worker result in the request ledger.

Use the attempt’s current stage and ID to find its original unfinished operation. Allow retry when the operation’s deadline has passed. Closing an unsubmitted attempt also seals its unfinished preparation operation, if present, in the same transaction. Save an item report with owner, attempt, item, reason, review status, and creation time.

On a successful replan, find the previous version’s preparing and open attempts and abandon them with a superseded reason. Resolve any unfinished preparation operation in the same transaction. Submitted grading keeps its saved inputs and lifecycle.
