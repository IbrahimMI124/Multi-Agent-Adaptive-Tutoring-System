# agentic-learning-platform/backend/app/agents/tutor/prompts.py

The prompt asks the model to teach within the assigned objective and strategy, using approved excerpts. It gives the model rules for handling a learner's mistake, choosing a focused hint, and offering a fresh unaided task after assisted success. The model quotes the current learner response for each observation and can recommend a strategy change for a later turn. During a start turn, it can quote an explicit preference from the learner's message.
