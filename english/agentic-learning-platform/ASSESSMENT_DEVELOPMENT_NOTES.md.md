# agentic-learning-platform/ASSESSMENT_DEVELOPMENT_NOTES.md

Explains how to start the separate Assessment-enabled API, configure the model and approved materials, and understand the current grounding and grading limits.

The runtime uses a model timeout with a longer operation lease. The worker sets its preparation instruction version, can report a scoped coverage gap, and evaluates rubric reasoning wherever the learner supplies it.

The validation directory contains provisional reference cases and a script that can compare real-model judgments repeatedly. A subject-matter reviewer still needs to review the cases and disagreements; a match is not evidence that learning occurred.

The application compares earlier prompt text locally rather than sending it to the model.
