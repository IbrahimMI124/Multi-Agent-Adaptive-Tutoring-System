# Learning Planner

See the canonical [Learning Planner specification](../../../../../LEARNING_PLANNER.md) and the [shared contracts](../../../../docs/AGENT-CONTRACTS.md#planner-actions).

Use [GroundedPlanner](worker.py) with a structured model, a Teaching Library,
and a catalogue query. Its [private drafts](drafts.py) contain source IDs,
which are resolved to approved metadata before returning a proposal.
[Study decisions](study.py) use the exact saved familiarity answer or
validated objective evidence from the completion assessment or verification.
Run `tests/test_grounded_planner.py` for publication and study behavior and
`tests/test_assessment_workflow.py` for review and progression.
