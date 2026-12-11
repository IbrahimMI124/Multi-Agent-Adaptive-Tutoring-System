# How the Orchestrator handles the first curriculum

The workflow receives a repository and a Planner. Its caller supplies the learner identity it has already authenticated. This slice exposes three operations. It uses the shared worker envelope for Planner requests and results.

## Preview a goal

Require a nonblank learner ID, request ID, and goal. Keep the goal and any clarification answers together as the inputs for replay. Reserve a preview ID before calling the Planner. If the learner resends an unfinished request, reuse the original preview ID and inputs.

A successful Planner response is either a clarification question or an interpreted preview. Return a clarification as a question. To answer it, the learner sends a new request ID with the original goal and the added clarification. For a completed preview, return its saved ID, its interpretation and milestones, and the next action, build the curriculum.

## Publish the first curriculum

Require a learner and request ID and a preview reference. Resolve a new build against the learner's saved preview. Use the preview's interpreted direction when none was supplied. Accept a supplied direction only if it is the interpreted direction or a listed alternative. Freeze the approved source references with the build inputs.

Ask the Planner for a proposal based on that exact goal and direction. Require the result to pass the shared curriculum contract: valid links and unique IDs, mandatory coverage, and an acyclic prerequisite graph. Once accepted, the repository activates version 1. The workflow reads and returns that version's roadmap. A second initial publication receives a conflict once an active plan exists.

## Read a roadmap

Read the requested version from the learner's own records. Return the entire plan and an entry for each course, including its syllabus. Use the same prerequisite calculation as course entry. Gather the distinct immediate prerequisites for each course in the order they appear in the plan. At this stage all prerequisites are outstanding. Courses with no prerequisites are available and the others show their blockers. The roadmap's next action is to open an available course.

## Shared worker result checks

A saved terminal result is read directly on replay. For new work, require a typed worker result and parse it again under the expected result contract. Its request ID, action, and references must match. A preview or proposal must keep the supplied goal, and a proposal must keep the chosen direction. A clarification can ask a question without changing those inputs. A timeout is a retryable unavailable issue. A malformed or inconsistent result is an invalid-output issue. A worker issue or accepted report goes through the repository's claim check. The caller receives the accepted output or the structured issue.

This workflow is callable independently of LibreChat. It does not calculate post-assessment eligibility or serve HTTP requests.

The roadmap loads the learner's course completion records for this specific version. Mark completed courses and remove those IDs from each successor's blockers.

For replan, load the learner’s expected active curriculum and their optional accepted updated preview. Freeze both with the reason and ask the Planner for a full replacement. Require matching references, accepted goal and direction, valid plan structure, and a nonblank rationale. Persist the winner under the next version. When replayed, return that version again with its current active or historical status. Read the active version directly for new study and use version-scoped completion when projecting any roadmap.
