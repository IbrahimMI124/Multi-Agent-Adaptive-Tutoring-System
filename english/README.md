# Tutor development in plain English

The Tutor implementation is on `codex/tutor` at `d382b16`. This companion follows the project's file-by-file format. Each filename appends `.md` to the path it explains.

- [Tutor requirements and runtime setup](TUTOR.md.md)
- [Teaching instructions](agentic-learning-platform/backend/app/agents/tutor/prompts.py.md), [request and result shapes](agentic-learning-platform/backend/app/agents/tutor/schemas.py.md), and [worker](agentic-learning-platform/backend/app/agents/tutor/worker.py.md)
- [Model adapter](agentic-learning-platform/backend/app/services/llm_service.py.md), [runtime](agentic-learning-platform/backend/app/tutor_runtime.py.md), and [learner API](agentic-learning-platform/backend/app/api/learner_app.py.md)
- [Component development](agentic-learning-platform/docs/COMPONENT-DEVELOPMENT.md.md) and [tests](agentic-learning-platform/tests/test_grounded_tutor.py.md)
