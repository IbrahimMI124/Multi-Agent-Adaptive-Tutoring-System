# agentic-learning-platform/tests/test_grounded_tutor.py

The tests exercise invalid citations, fabricated observations, missing or unavailable material, stale exercise IDs, and assistance from saved practice. They check that a learner can ask to change strategy and that the current turn still uses the assigned instructions.

The API test simulates a timeout and retries the same turn. It checks that the learner resumes the exact exercise, practices independently after using a hint, and confirms before moving to the next objective. The test uses a scripted model response so it measures application behavior with controlled inputs.
