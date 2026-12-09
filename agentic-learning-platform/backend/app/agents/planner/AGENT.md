# Learning Planner

See the canonical [Learning Planner specification](../../../../../LEARNING_PLANNER.md) and the [shared contracts](../../../../docs/AGENT-CONTRACTS.md#planner-actions).

Use [GroundedPlanner](worker.py) with a structured model, a Teaching Library,
and a catalogue query. Its [private drafts](drafts.py) contain source IDs,
which are resolved to approved metadata before returning a proposal.
Run `tests/test_grounded_planner.py` for the injected model and publication tests.
