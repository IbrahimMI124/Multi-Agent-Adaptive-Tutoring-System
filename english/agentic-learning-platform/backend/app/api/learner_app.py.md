# What the authenticated HTTP application exposes

Construct the app with a database, seeded accounts, a Planner, and a Tutor. It connects curriculum publication, study, and teaching to one operation ledger. Health and sign-in can be reached without a learner session. Every learning route resolves the learner through the authentication layer. Request bodies cannot set learner ownership.

| Route | What happens |
| --- | --- |
| Send a goal preview | Save or replay the interpretation based on a request ID, goal, and any clarification. |
| Publish a curriculum | Publish the first version from an owned preview and optional selected direction. |
| Read a roadmap | Read the signed-in learner's version, including prerequisites and syllabi. |
| Open the course | Require the learner's entry choice. True starts as planned, false asks for familiarity on first entry. Existing sessions keep their current activity. |
| Respond to familiarity | Answer the exact saved question or continue as planned. Return the next saved question or resulting assignment. |
| Resume by session ID | Read the owned assignment, active objective, strategy identity, recent transcript, and exact pending exercise. |
| Send a Tutor turn | Start instruction, forward a learner message, or submit the answer to the matching exercise. Return the accepted reply and next action. |

Session responses show at most eight recent turns and expose strategy identity and version without its instructions. Tutor responses carry a turn ID, reply, approved source references, and the exercise, without raw worker observations. For a study view, show any pending familiarity question, a public note and skipped instruction IDs. The next action is to respond to familiarity, start the normal completion assessment if no instruction remains, answer a pending exercise, or take a teaching turn. Tutor turn responses continue to select between answering the exercise and taking another teaching turn. The learner response does not contain private context or an entire worker report.

Unknown or unowned references map to 404, conflicts to 409, retryable worker unavailability to 503, and invalid worker reports to 502. The attempt view offers a retry when the original reservation has expired. Validation of sign-in hides submitted credential values. Responses carry a no-store cache directive.

The API additionally confirms a saved study revision, starts completion or an eligible targeted check or verification, reads a saved attempt, and accepts a final answer per item. The public attempt shows its state, scope, prompts, feedback, objective status, and next action. The study view advertises a resumable attempt and course completion or verification readiness. Private grading snapshots and keys are excluded.

Retry and abandon accept a request ID and the owned attempt ID. Retry returns the current attempt. Abandon returns the closed attempt and the latest public study view. Reporting takes the exact item ID and the learner’s reason, then returns a pending review receipt.

Each objective result based on exactly one item includes a public note explaining that limited coverage.

The objective-advance route takes the saved assignment revision, current objective ID, and an optional exact exercise ID when the learner sets it aside. It returns the remaining study action. A turn and resume surface a suggestion only while the accepted suggestion applies. When all assigned instruction is complete, study offers finish-study confirmation.

The learner can ask for the active roadmap directly, read a named version, or explicitly request a replacement for the expected active version. Roadmaps include owned session references. Study history includes the session’s assessment IDs. Attempt displays identify the original version and whether it is active. Previously submitted grading can still be inspected or retried in history.

The app factory accepts an optional worker lease duration. It defaults to 30 seconds; the model-backed Assessment runtime sets a longer lease than its model timeout so slow preparation and grading can finish before the reservation expires.
