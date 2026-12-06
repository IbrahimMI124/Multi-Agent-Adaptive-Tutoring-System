# What the authenticated HTTP application exposes

Construct the app with a database, seeded accounts, a Planner, and a Tutor. It connects curriculum publication, study, and teaching to one operation ledger. Health and sign-in can be reached without a learner session. Every learning route resolves the learner through the authentication layer. Request bodies cannot set learner ownership.

| Route | What happens |
| --- | --- |
| Send a goal preview | Save or replay the interpretation based on a request ID, goal, and any clarification. |
| Publish a curriculum | Publish the first version from an owned preview and optional selected direction. |
| Read a roadmap | Read the signed-in learner's version, including prerequisites and syllabi. |
| Open the course | Require an explicit true start-as-planned choice and return that learner's current session or create one. |
| Resume by session ID | Read the owned assignment, active objective, strategy identity, recent transcript, and exact pending exercise. |
| Send a Tutor turn | Start instruction, forward a learner message, or submit the answer to the matching exercise. Return the accepted reply and next action. |

Session responses show at most eight recent turns and expose strategy identity and version without its instructions. Tutor responses carry a turn ID, reply, approved source references, and the exercise, without raw worker observations. If there is a pending exercise, the next action is to answer it. Otherwise the next action is another teaching turn. The learner response does not contain private context or an entire worker report.

Unknown or unowned references map to 404, conflicts to 409, retryable worker unavailability to 503, and invalid worker reports to 502. Only retryable issues suggest retry. Validation of sign-in hides submitted credential values. Responses carry a no-store cache directive.
