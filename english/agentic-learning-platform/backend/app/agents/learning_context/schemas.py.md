# The learner context data structures

A private record belongs to a course and curriculum version within a session. It carries preferences, evidence entries, and the transcript, plus an optional course summary and any objective summaries. A snapshot contains the allowed subset of this information for the Tutor.

Each summary has a session, revision, cursor turn ID, text, and an optional objective ID. A proposal carries the expected current revision and proposed cursor. The optional objective field keeps older course-wide summaries readable.
