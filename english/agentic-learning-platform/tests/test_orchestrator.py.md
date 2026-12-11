# What the Tutor coordination tests verify

Accept hinted practice as scoped evidence and pass it to the next Tutor request. A follow-up independent exercise uses a fresh ID and yields independent practice evidence. Replaying a request avoids another worker call. Retry with the identical frozen request, reject mismatched turn references, and reject unowned sessions.

Accept repeated difficulty only after distinct accepted turns for the current objective include a submitted exercise, with no duplicate count from replay. Reset that count at a switch. If the Tutor recommends an unknown strategy, keep the valid reply and the original strategy.

Two chat-only difficulty reports leave the current strategy selected. A new turn upgrades older registered instructions and commits the new version without creating a strategy-switch record.

Confirm a fresh unaided response can support a suggestion and that a repeated prompt under a different ID cannot. Preserve the pending exercise when a reply omits it. Reject any attempt to give a new exercise an already answered exercise ID.
