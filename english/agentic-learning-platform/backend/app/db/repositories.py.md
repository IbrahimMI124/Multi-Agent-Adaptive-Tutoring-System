# How the repository reserves and accepts work

The repository handles previews, curriculum versions, and the operation ledger shared by curriculum and study. Its generic apply operation validates the claim before it calls the supplied write step. A returned value becomes the saved result. When the write step returns no value, the ledger expires the lease for retry. An operation claim contains the owner, request ID, frozen worker request, current token, and any already saved terminal result. Rejections carry a structured issue with a short reason and, where applicable, a flag saying the caller can retry.

## Before calling the Planner

1. Hash the submitted input and start a write transaction. Locate the operation by learner ID and request ID.
2. For a saved operation, compare the action and input fingerprint. If either differs, report a request conflict. If it already has a terminal result, return that result for replay. If its claim is still current, report that it is in progress and can be retried later.
3. If a claim expired, give the same frozen request a fresh token and deadline. If it is a new operation, ask the workflow to assemble the request in the transaction, then save the request, token, and deadline together.
4. End the transaction. The workflow can now invoke the worker without holding a SQLite write lock.

When assembling a new curriculum request, look up the preview under the current learner. An unknown preview and a preview owned by someone else both appear unavailable. Reject a new publication if the learner already has an active route and direct them toward replan.

## When the Planner responds

1. Start another write transaction and load the current operation. If a terminal result is already present, return it. Otherwise check that the token still belongs to this claim and its deadline has not passed. An expired claim has no effects.
2. On a retryable issue, expire this claim so the caller can retry immediately with the saved request.
3. On a goal preview, save the preview with the ID reserved before the call. A clarification has no publishable preview record.
4. On a curriculum proposal, check again for an active route inside this transaction. This second check matters when two different builds start before either finishes. If another build already won, save a conflict as the terminal result. Otherwise insert version 1 and mark it active.
5. Save the terminal result in the same transaction as any preview or curriculum write. Subsequent calls with matching inputs replay that result.

Reading a curriculum requires both the owner and version. The repository validates the stored proposal when loading it and returns it with its version. Another learner requesting the same version sees the same unavailable issue as for a missing version.

Curriculum reads can also list the learner's completed course IDs for the requested version. The roadmap uses these scoped rows to compute blockers.

For a database-only action, compare the action and input fingerprint before replaying a result. Save a new effect and replay result together. Assessment recovery can reclaim a server-selected original operation when its reservation has expired and no accepted result exists. The claim gets a new token and deadline and keeps the original request ID and inputs.

Freeze the owned expected active version and owned preview reference. At replan commit, read the version again, reject a stale publication, and apply activation, revision metadata, and supersession together with the operation result. Failed or retryable planning leaves the prior plan active. The roadmap reads version, scoped completions, owned study sessions, and revision metadata together.
