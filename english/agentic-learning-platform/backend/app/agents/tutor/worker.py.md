# agentic-learning-platform/backend/app/agents/tutor/worker.py

The worker checks that the objective, assignment, learner context, and any submitted exercise belong together. It looks up approved excerpts using the objective and its published source IDs. The lookup receives educational details only. The model receives the excerpts and the scoped teaching context that it needs for the turn.

The model drafts a reply, possible exercise, observations, and a recommendation. The worker checks source IDs and resolves them to the published references. It checks that an observation quotes the current learner response and limits observations on start turns to explicit preferences. It assigns exercise IDs locally and determines how much help the learner had from the saved exercise history. An exercise can stay pending with the same prompt and additional recorded help. After assisted success, the next task must differ and start without help. A suggestion to advance needs an unaided demonstration, and the Orchestrator checks practice history and waits for learner confirmation.

A source match verifies where the material came from. A course reviewer can check whether the excerpt supports the explanation, whether the observation is fair, and whether a new prompt asks for meaningfully different reasoning.
