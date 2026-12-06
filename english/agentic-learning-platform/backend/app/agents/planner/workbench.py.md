# What the workbench Planner returns

For goal preview, return the incoming goal together with the seeded direction and milestone. For building, return the seeded syllabus and prerequisite graph with the exact preview goal and selected direction from the request. Copy the request ID, action, and references into every result. Requests for familiarity, review, or replan return an unavailable issue. This keeps the HTTP integration reproducible while the real academic Planner is still being developed.
