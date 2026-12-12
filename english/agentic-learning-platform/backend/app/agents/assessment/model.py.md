# agentic-learning-platform/backend/app/agents/assessment/model.py

The model interface accepts an instruction, task data, and a JSON schema, and returns structured text. The HTTP adapter sends a non-streaming Chat Completions request. A timeout is reported separately; connection errors and retryable HTTP statuses become an unavailable issue. No learner-specific values are logged by this adapter.
