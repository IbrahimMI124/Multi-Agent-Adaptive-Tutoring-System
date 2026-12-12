# How a learner starts or resumes a course

On first entry, the learner can start as planned or ask for optional familiarity. Require a nonblank learner, request, and course ID. Ask the repository to start or restore a session for the specified active curriculum version.

When constructing a new session, find the course in the published route. Reject an unknown course. Use the same prerequisite calculation as the roadmap. If a predecessor is outstanding, report why entry is blocked and include the predecessor IDs. At this stage every prerequisite stays outstanding because assessment has yet to record completions.

For an available course, assign the mandatory objectives in syllabus order and choose the first as the active objective. Start at assignment revision 1, save the current version of the guided-practice strategy, and generate a session ID with an empty transcript and practice record. The repository decides which session to use if one already exists. Resuming by ID delegates to that ownership-checked repository read.

For an opt-in, prepare the same default assignment and let the Planner provide the first question before storing the new session. For a familiarity response, reserve the action against the owned session. If the question is missing or has changed, return an issue. To continue as planned, clear the question and keep the assignment. Otherwise record the self-report and ask the Planner whether to follow up or adapt the assignment. Commit the result against the frozen session snapshot.

Course entry now receives a set of owned, versioned completed prerequisites. The same calculation used for the roadmap admits successors only when their blockers are satisfied.

New study sessions use the guided-practice instructions from the Orchestrator’s strategy registry. Reopening restores any accepted switch and summary already saved.

Advance after matching the saved revision and current objective. If the learner sets aside unfinished work, require its exact pending exercise ID. Select the next objective in syllabus order from the current study or review assignment and increment the revision. Clear the last objective when its instruction ends and retain the assignment for confirmation.
