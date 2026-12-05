# Orchestrator in plain English

This branch describes [implementation commit f84c0f7](https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System/commit/f84c0f7). Both branches start at workbench commit `9307f3a`. Read a file's English equivalent next to its implementation to check what happens, what is saved, and which conditions cause rejection.

| Implementation file | English version |
| --- | --- |
| [agentic-learning-platform/backend/app/db/database.py](https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System/blob/f84c0f7/agentic-learning-platform/backend/app/db/database.py) | [English equivalent](agentic-learning-platform/backend/app/db/database.py.md) |
| [agentic-learning-platform/backend/app/db/repositories.py](https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System/blob/f84c0f7/agentic-learning-platform/backend/app/db/repositories.py) | [English equivalent](agentic-learning-platform/backend/app/db/repositories.py.md) |
| [agentic-learning-platform/backend/app/orchestrator/ORCHESTRATOR.md](https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System/blob/f84c0f7/agentic-learning-platform/backend/app/orchestrator/ORCHESTRATOR.md) | [English equivalent](agentic-learning-platform/backend/app/orchestrator/ORCHESTRATOR.md.md) |
| [agentic-learning-platform/backend/app/orchestrator/workflows.py](https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System/blob/f84c0f7/agentic-learning-platform/backend/app/orchestrator/workflows.py) | [English equivalent](agentic-learning-platform/backend/app/orchestrator/workflows.py.md) |
| [agentic-learning-platform/docs/COMPONENT-DEVELOPMENT.md](https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System/blob/f84c0f7/agentic-learning-platform/docs/COMPONENT-DEVELOPMENT.md) | [English equivalent](agentic-learning-platform/docs/COMPONENT-DEVELOPMENT.md.md) |
| [agentic-learning-platform/docs/DATABASE-SCHEMA.md](https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System/blob/f84c0f7/agentic-learning-platform/docs/DATABASE-SCHEMA.md) | [English equivalent](agentic-learning-platform/docs/DATABASE-SCHEMA.md.md) |
| [agentic-learning-platform/tests/test_curriculum_workflow.py](https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System/blob/f84c0f7/agentic-learning-platform/tests/test_curriculum_workflow.py) | [English equivalent](agentic-learning-platform/tests/test_curriculum_workflow.py.md) |

The [baseline catalog](BASELINE.md) covers the other 85 tracked files and links to their unchanged contents.

For a manual walkthrough, start with the workflow and test equivalents. Trace a learner's goal through preview and publication, then trace what happens when the worker returns after its request has already been reclaimed.
