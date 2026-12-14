# Multi-Agent Adaptive Tutoring System

A course project that turns a free-form goal into a university-grounded curriculum, then adapts instruction and assessment as the learner progresses.

## Active specifications

- [Architecture and MVP decisions](agentic-learning-platform/docs/ARCHITECTURE.md)
- [Requirements and assessment policy](agentic-learning-platform/docs/REQUIREMENTS.md)
- [Research basis for teaching and assessment](agentic-learning-platform/docs/PEDAGOGY-AND-ASSESSMENT.md)
- [Shared agent contracts](agentic-learning-platform/docs/AGENT-CONTRACTS.md)
- [Workflows and API](agentic-learning-platform/docs/WORKFLOWS.md)
- [MVP data schema](agentic-learning-platform/docs/DATABASE-SCHEMA.md)
- [Planner](LEARNING_PLANNER.md), [Orchestrator](LEARNING_ORCHESTRATOR.md), [Tutor](TUTOR.md), and [Assessment](ASSESSMENT.md)
- [Learning Context](agentic-learning-platform/backend/app/agents/learning_context/AGENT.md) and [Teaching Library](agentic-learning-platform/docs/TEACHING-LIBRARY.md)

The implementation directory contains the project scaffold. The [integration acceptance cases](agentic-learning-platform/docs/REQUIREMENTS.md#integration-acceptance) define the first executable slice.

The [Study Studio](agentic-learning-platform/docs/ARCHITECTURE.md#learner-workspace) at `/study` offers dedicated planning, study, and assessment views with sources and visible agent handoffs. The [LibreChat workbench](agentic-learning-platform/infra/librechat/README.md) offers the same saved workflow through authenticated chat Actions. See the [DevOps setup](devops/README.md) for model and web retrieval configuration.

The [documentation audit](DOCUMENTATION_REVIEW.md), [previous issue register](review.txt), and [raw design transcript](transcript_temp.txt) record the earlier design. The active specifications above govern implementation.
