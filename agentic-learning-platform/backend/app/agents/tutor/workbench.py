"""Synthetic practice turns for the local learner workbench."""

from .schemas import AdvisoryAction, Exercise, Observation, TeachOutput, TeachRequest, TeachResult


class WorkbenchTutor:
    def teach_turn(self, request: TeachRequest) -> TeachResult:
        turn = request.payload
        objective_id = turn.objective.id
        observations = ()
        pending = None
        attempt = turn.learner_input
        if attempt.kind == "exercise_answer" and turn.pending_exercise is not None:
            assistance = turn.pending_exercise.assistance_history
            assert request.references.turn_id is not None
            observations = (Observation(
                objective_id=objective_id, turn_id=request.references.turn_id, exercise_id=attempt.exercise_id,
                kind="answered_practice", evidence="The learner provided an explanation for the fixture exercise.",
                assistance=assistance[-1] if assistance else "independent",
            ),)
            reply = "Now explain the same distinction using a different example."
        elif turn.context.evidence and turn.context.evidence[-1].assistance == "hinted":
            reply = "Try a new example independently before asking for another hint."
        else:
            if objective_id == "abstraction":
                reply = "Try this practice exercise. Hint: distinguish the public contract from internal details."
                prompt = "What can callers rely on when the implementation behind an interface changes?"
            else:
                reply = "Try this practice exercise. Hint: separate the caller's obligations from the guarantee."
                prompt = "Who must satisfy the condition before the call?"
            pending = Exercise(
                id=f"{request.references.turn_id}-exercise", objective_id=objective_id,
                prompt=prompt, assistance_history=("hinted",),
            )
        return TeachResult(
            request_id=request.request_id, action=request.action, references=request.references,
            output=TeachOutput(
                objective_id=objective_id, reply=reply, observations=observations, pending_exercise=pending,
                recommended_next_action=AdvisoryAction(
                    action="practice", objective_ids=(objective_id,), reason="Exercise the current objective.",
                ),
            ),
        )
