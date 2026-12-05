from app.agents.tutor.schemas import AdvisoryAction, Exercise, Observation, TeachOutput, TeachResult

from . import envelope


class FixtureTutor:
    def __init__(self):
        self.requests = []

    def teach_turn(self, request):
        self.requests.append(request)
        turn = request.payload
        objective_id = turn.objective.id
        observations = ()
        pending = None
        attempt = turn.learner_input
        if attempt.kind == "exercise_answer":
            assistance = turn.pending_exercise.assistance_history
            observations = (Observation(
                objective_id=objective_id, turn_id=request.references.turn_id, exercise_id=attempt.exercise_id,
                kind="answered_practice", evidence="The learner provided an explanation for the fixture exercise.",
                assistance=assistance[-1] if assistance else "independent",
            ),)
            reply = "Now explain the same distinction using a different example."
        elif turn.context.evidence and turn.context.evidence[-1].assistance == "hinted":
            reply = "Try a new example independently before asking for another hint."
        else:
            reply = "Try this practice exercise. Hint: separate the caller's obligations from the guarantee."
            pending = Exercise(
                id=f"{request.references.turn_id}-exercise", objective_id=objective_id,
                prompt="Who must satisfy the condition before the call?", assistance_history=("hinted",),
            )
        return TeachResult(**envelope(request), output=TeachOutput(
            objective_id=objective_id, reply=reply, observations=observations, pending_exercise=pending,
            recommended_next_action=AdvisoryAction(
                action="practice", objective_ids=(objective_id,), reason="Exercise the current objective.",
            ),
        ))
