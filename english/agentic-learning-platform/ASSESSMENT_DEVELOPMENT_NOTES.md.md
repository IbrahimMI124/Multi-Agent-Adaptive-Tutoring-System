# agentic-learning-platform/ASSESSMENT_DEVELOPMENT_NOTES.md

Explains how to start the separate Assessment-enabled API, configure the model and approved materials, and understand the current grounding and grading limits.

The runtime uses a model timeout with a longer operation lease. The worker sets its preparation instruction version, can report a scoped coverage gap, and evaluates rubric reasoning wherever the learner supplies it.

The validation directory contains provisional reference cases and a script that can compare real-model judgments repeatedly. A subject-matter reviewer still needs to review the cases and disagreements; a match is not evidence that learning occurred.

The application compares earlier prompt text locally rather than sending it to the model.

For a local development-only model-backed API, initialize a new private directory with `PYTHONPATH=backend python -m app.assessment_demo --directory PATH`, set the model endpoint, model name and API key, and use the printed environment and launch command. Sign in with the generated account through the API documentation. The seeded synthetic materials are not approved for real learners. A reviewed material record can be required using the documented review settings; generated items and keys still need review.

The real runtime requires a material review attestation by default. The synthetic demo explicitly sets `ASSESSMENT_REQUIRE_REVIEWED_MATERIALS=0`; actual courses should supply a reviewed record. Existing configurations must now supply a record or explicitly select development mode.

The current local freshness screen combines character, reordered-token and limited English alias overlap. It can miss paraphrases and reject different tasks; it is not a semantic guarantee.
