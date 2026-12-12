# agentic-learning-platform/backend/app/services/llm_service.py

The Tutor reuses the same JSON-generation adapter as the Planner branch. It sends the instructions, task data, and expected JSON shape to a configured Chat Completions endpoint. It returns the model's structured text to the worker for validation and distinguishes timeout, endpoint errors, and malformed responses.
