# How the authenticated API is tested

Build the app in process with two seeded test learners, a temporary SQLite file, and the deterministic workers.

1. Sign in under both identities and verify the cookie settings. B cannot publish from A's preview, read A's curriculum, open A's course, resume A's study session, or post a turn to it. A cannot open the course with a prerequisite. A opens the available course, creates an exercise, and resumes it. The ID is unchanged and neither raw context nor observations are exposed. Forging a learner ID in a turn body is rejected. B can still create a distinct version 1 and session of their own.
2. Check that a missing sign-in and a wrong password fail. A foreign browser Origin cannot mutate state using the cookie. The same token works for a server bearer client until sign-out, after which the bearer also fails.
3. Verify the API rejects opening a course without an explicit entry choice and that an expired database session cannot read a route.

4. Open with familiarity, verify another learner cannot answer the owned question, then report familiarity with both objectives. The API removes the study assignment, points to the normal completion assessment, blocks Tutor turns, and leaves Architecture Choices locked.

The test app shares the deterministic Assessment adapter used by the workbench. The assessment workflow suite separately exercises the authenticated attempt routes.
