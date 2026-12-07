# Files inherited from the workbench

These files are identical on both branches. This catalog describes what each does. Follow the links for the inherited source or specification. The main [review index](README.md) contains fuller English equivalents for each file changed by the Orchestrator implementation.

| Inherited file | Behavior or purpose |
| --- | --- |
| [.gitignore](../.gitignore) | Keeps Python artifacts, local environments, secrets, databases, build outputs, and editor files out of Git. |
| [ASSESSMENT.md](../ASSESSMENT.md) | Defines preparation, immutable grading inputs, offline scoring, scoped feedback, and assessment failure handling. |
| [DOCUMENTATION_REVIEW.md](../DOCUMENTATION_REVIEW.md) | Records the pitfalls discovered in the historical design and the choices adopted in the MVP. |
| [LEARNING_PLANNER.md](../LEARNING_PLANNER.md) | Defines how Planner proposes a goal direction, DAG, teaching assignments, and replans from approved material. |
| [README.md](../README.md) | Indexes the canonical project specifications, the first executable slice, and the historical design files. |
| [agentic-learning-platform/.gitignore](../agentic-learning-platform/.gitignore) | Excludes downloaded workbench files and private runtime data in the local directory. |
| [agentic-learning-platform/AGENTS.md](../agentic-learning-platform/AGENTS.md) | Points contributors to the shared contracts and asks them to update linked specifications together. |
| [agentic-learning-platform/README.md](../agentic-learning-platform/README.md) | Directs implementers to project specs, component tests, and the LibreChat workbench. |
| [agentic-learning-platform/backend/app/__init__.py](../agentic-learning-platform/backend/app/__init__.py) | Empty Python package marker. Importing it runs no application logic. |
| [agentic-learning-platform/backend/app/agents/assessment/AGENT.md](../agentic-learning-platform/backend/app/agents/assessment/AGENT.md) | Points from the Assessment package to the canonical Assessment Engine specification. |
| [agentic-learning-platform/backend/app/agents/assessment/__init__.py](../agentic-learning-platform/backend/app/agents/assessment/__init__.py) | Empty Python package marker. Importing it runs no application logic. |
| [agentic-learning-platform/backend/app/agents/assessment/agent.py](../agentic-learning-platform/backend/app/agents/assessment/agent.py) | Defines two worker calls: prepare an assessment and grade a saved submission. |
| [agentic-learning-platform/backend/app/agents/assessment/prompts.py](../agentic-learning-platform/backend/app/agents/assessment/prompts.py) | Empty reserved implementation file. It defines no application behavior at this commit. |
| [agentic-learning-platform/backend/app/agents/learning_context/__init__.py](../agentic-learning-platform/backend/app/agents/learning_context/__init__.py) | Empty Python package marker. Importing it runs no application logic. |
| [agentic-learning-platform/backend/app/agents/learning_context/prompts.py](../agentic-learning-platform/backend/app/agents/learning_context/prompts.py) | Empty reserved implementation file. It defines no application behavior at this commit. |
| [agentic-learning-platform/backend/app/agents/planner/AGENT.md](../agentic-learning-platform/backend/app/agents/planner/AGENT.md) | Points contributors from the package to the Planner specification. |
| [agentic-learning-platform/backend/app/agents/planner/__init__.py](../agentic-learning-platform/backend/app/agents/planner/__init__.py) | Empty Python package marker. Importing it runs no application logic. |
| [agentic-learning-platform/backend/app/agents/planner/agent.py](../agentic-learning-platform/backend/app/agents/planner/agent.py) | Declares goal preview, curriculum build, familiarity, review recommendation, and replan worker calls. |
| [agentic-learning-platform/backend/app/agents/planner/prompts.py](../agentic-learning-platform/backend/app/agents/planner/prompts.py) | Empty reserved implementation file. It defines no application behavior at this commit. |
| [agentic-learning-platform/backend/app/agents/planner/schemas.py](../agentic-learning-platform/backend/app/agents/planner/schemas.py) | Defines the action-specific Planner inputs and outputs, including a bounded familiarity prompt budget and alternate preview outcomes. |
| [agentic-learning-platform/backend/app/agents/tutor/AGENT.md](../agentic-learning-platform/backend/app/agents/tutor/AGENT.md) | Points contributors from the package to the Tutor specification. |
| [agentic-learning-platform/backend/app/agents/tutor/__init__.py](../agentic-learning-platform/backend/app/agents/tutor/__init__.py) | Empty Python package marker. Importing it runs no application logic. |
| [agentic-learning-platform/backend/app/agents/tutor/agent.py](../agentic-learning-platform/backend/app/agents/tutor/agent.py) | Declares a teaching-turn worker call returning a report instead of changing learner records. |
| [agentic-learning-platform/backend/app/agents/tutor/prompts.py](../agentic-learning-platform/backend/app/agents/tutor/prompts.py) | Empty reserved implementation file. It defines no application behavior at this commit. |
| [agentic-learning-platform/backend/app/api/__init__.py](../agentic-learning-platform/backend/app/api/__init__.py) | Empty Python package marker. Importing it runs no application logic. |
| [agentic-learning-platform/backend/app/api/assessments.py](../agentic-learning-platform/backend/app/api/assessments.py) | Empty reserved implementation file. It defines no application behavior at this commit. |
| [agentic-learning-platform/backend/app/api/learning_plans.py](../agentic-learning-platform/backend/app/api/learning_plans.py) | Empty reserved implementation file. It defines no application behavior at this commit. |
| [agentic-learning-platform/backend/app/api/tutoring.py](../agentic-learning-platform/backend/app/api/tutoring.py) | Empty reserved implementation file. It defines no application behavior at this commit. |
| [agentic-learning-platform/backend/app/config.py](../agentic-learning-platform/backend/app/config.py) | Empty reserved implementation file. It defines no application behavior at this commit. |
| [agentic-learning-platform/backend/app/contracts/__init__.py](../agentic-learning-platform/backend/app/contracts/__init__.py) | Empty Python package marker. Importing it runs no application logic. |
| [agentic-learning-platform/backend/app/contracts/common.py](../agentic-learning-platform/backend/app/contracts/common.py) | Defines strict worker envelopes, operation references, issues, exact-one-result validation, and request/result correlation. |
| [agentic-learning-platform/backend/app/contracts/events.py](../agentic-learning-platform/backend/app/contracts/events.py) | Defines evidence provenance, learner preferences, and teaching transcript turns. |
| [agentic-learning-platform/backend/app/contracts/models.py](../agentic-learning-platform/backend/app/contracts/models.py) | Defines curriculum records and validates unique IDs, references, mandatory coverage, milestone membership, and prerequisite acyclicity. |
| [agentic-learning-platform/backend/app/db/__init__.py](../agentic-learning-platform/backend/app/db/__init__.py) | Empty Python package marker. Importing it runs no application logic. |
| [agentic-learning-platform/backend/app/db/models.py](../agentic-learning-platform/backend/app/db/models.py) | Empty reserved implementation file. It defines no application behavior at this commit. |
| [agentic-learning-platform/backend/app/main.py](../agentic-learning-platform/backend/app/main.py) | Runs the original disposable LibreChat API with synthetic plans, study sessions, follows up on failed objectives, and clears prerequisites after eligible evidence. It stores local demo state in SQLite and replays accepted request IDs. |
| [agentic-learning-platform/backend/app/orchestrator/__init__.py](../agentic-learning-platform/backend/app/orchestrator/__init__.py) | Empty Python package marker. Importing it runs no application logic. |
| [agentic-learning-platform/backend/app/services/__init__.py](../agentic-learning-platform/backend/app/services/__init__.py) | Empty Python package marker. Importing it runs no application logic. |
| [agentic-learning-platform/backend/app/services/curriculum_service.py](../agentic-learning-platform/backend/app/services/curriculum_service.py) | Empty reserved implementation file. It defines no application behavior at this commit. |
| [agentic-learning-platform/backend/app/services/knowledge_service.py](../agentic-learning-platform/backend/app/services/knowledge_service.py) | Defines a topic-and-depth lookup contract and returns approved material, a coverage gap, or an unavailable issue. |
| [agentic-learning-platform/backend/app/services/llm_service.py](../agentic-learning-platform/backend/app/services/llm_service.py) | Empty reserved implementation file. It defines no application behavior at this commit. |
| [agentic-learning-platform/backend/requirements-dev.txt](../agentic-learning-platform/backend/requirements-dev.txt) | Installs backend runtime requirements and pytest for development. |
| [agentic-learning-platform/backend/requirements.txt](../agentic-learning-platform/backend/requirements.txt) | Lists the HTTP server, client, and validation packages needed to run the backend. |
| [agentic-learning-platform/docs/ARCHITECTURE.md](../agentic-learning-platform/docs/ARCHITECTURE.md) | Defines component ownership, application structure, source provenance, persistence boundaries, and the v1 scope decisions. |
| [agentic-learning-platform/docs/REQUIREMENTS.md](../agentic-learning-platform/docs/REQUIREMENTS.md) | States learner requirements, assessment progression rules, and the project integration acceptance cases. |
| [agentic-learning-platform/docs/TEACHING-LIBRARY.md](../agentic-learning-platform/docs/TEACHING-LIBRARY.md) | Defines how workers obtain approved educational material and which records and excerpts the shared library may store. |
| [agentic-learning-platform/infra/librechat/agents.json](../agentic-learning-platform/infra/librechat/agents.json) | Gives the four demo agents their display names, starter prompts, and limits on what they can claim. |
| [agentic-learning-platform/infra/librechat/bridge_proxy.py](../agentic-learning-platform/infra/librechat/bridge_proxy.py) | Forwards LibreChat completion requests over the local Unix socket and reports a service-unavailable error when that connection fails. |
| [agentic-learning-platform/infra/librechat/codex_adapter.py](../agentic-learning-platform/infra/librechat/codex_adapter.py) | Checks the bridge key, runs Codex with structured output, and converts a reply or allowed function call into OpenAI-compatible responses. |
| [agentic-learning-platform/infra/librechat/stub.Dockerfile](../agentic-learning-platform/infra/librechat/stub.Dockerfile) | Builds the Python image with the demo API and the bridge proxy code. |
| [agentic-learning-platform/infra/librechat/workbench-action.json](../agentic-learning-platform/infra/librechat/workbench-action.json) | Describes the demo learner routes as OpenAPI operations that LibreChat exposes as tools. |
| [agentic-learning-platform/tests/__init__.py](../agentic-learning-platform/tests/__init__.py) | Empty Python package marker. Importing it runs no application logic. |
| [agentic-learning-platform/tests/conftest.py](../agentic-learning-platform/tests/conftest.py) | Provides lazy per-component pytest fixtures for workers, course context, teaching strategy, and the in-memory repository. |
| [agentic-learning-platform/tests/fakes/__init__.py](../agentic-learning-platform/tests/fakes/__init__.py) | Provides the helper that echoes an incoming worker request's envelope in fixture responses. |
| [agentic-learning-platform/tests/fakes/library.py](../agentic-learning-platform/tests/fakes/library.py) | Returns the one approved fixture reference for matching topic and depth and reports a coverage gap otherwise. |
| [agentic-learning-platform/tests/fakes/planner.py](../agentic-learning-platform/tests/fakes/planner.py) | Produces deterministic previews, routes, familiarity questions, review recommendations, and replan proposals. |
| [agentic-learning-platform/tests/test_assessment.py](../agentic-learning-platform/tests/test_assessment.py) | Checks offline grading, public/private separation, scoped fresh verification, reasoning criteria, and absent inputs. |
| [agentic-learning-platform/tests/test_planner.py](../agentic-learning-platform/tests/test_planner.py) | Checks preview/build, coverage and acyclicity, familiarity budget, scoped review, and replan rationale. |
| [agentic-learning-platform/tests/test_teaching_library.py](../agentic-learning-platform/tests/test_teaching_library.py) | Checks that matching queries have approved provenance and unsupported scope reports a gap. |
| [agentic-learning-platform/tests/test_tutor.py](../agentic-learning-platform/tests/test_tutor.py) | Checks that an answered exercise survives the structured contract with its matching turn, exercise, and hint provenance. |
| [agentic-learning-platform/tests/test_workbench_flow.py](../agentic-learning-platform/tests/test_workbench_flow.py) | Exercises the disposable learner API, including prerequisite gating, assessment and review, fresh verification, and replay. |
| [review.txt](../review.txt) | Preserves the original issue register for traceability. Current dispositions are in the architecture document. |
| [transcript_temp.txt](../transcript_temp.txt) | Preserves design discussion as historical context and does not define current application behavior. |
