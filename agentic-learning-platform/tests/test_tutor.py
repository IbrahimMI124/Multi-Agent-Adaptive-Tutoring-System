from app.agents.learning_context.agent import tutor_snapshot
from app.agents.tutor.schemas import LearnerInput, TeachInput, TeachRequest, TeachResult
from app.contracts.common import References

from .component_fixtures import CONTRACTS


def test_tutor_reports_hint_provenance_and_round_trips_contract(
    tutor, context_record, tutor_assignment, teaching_strategy,
):
    objective = CONTRACTS.objectives[0]
    first = TeachRequest(
        request_id="teach-1", action="teach_turn",
        references=References(curriculum_version=1, course_id=context_record.course_id,
                              session_id=context_record.session_id, turn_id="turn-1"),
        payload=TeachInput(
            objective=objective, assignment=tutor_assignment, assignment_revision=1, strategy=teaching_strategy,
            context=tutor_snapshot(context_record, frozenset({objective.id})),
            learner_input=LearnerInput(kind="start"), approved_sources=objective.sources,
        ),
    )
    exercise = tutor.teach_turn(first).output.pending_exercise
    answer = first.model_copy(update={
        "request_id": "teach-2",
        "references": first.references.model_copy(update={"turn_id": "turn-2"}),
        "payload": first.payload.model_copy(update={
            "pending_exercise": exercise,
            "learner_input": LearnerInput(kind="exercise_answer", exercise_id=exercise.id, text="The caller."),
        }),
    })
    received = TeachRequest.model_validate_json(answer.model_dump_json())
    report = TeachResult.model_validate_json(tutor.teach_turn(received).model_dump_json())
    observation, = report.output.observations
    assert report.matches(answer)
    assert (observation.turn_id, observation.exercise_id, observation.assistance) == ("turn-2", exercise.id, "hinted")
    assert context_record.evidence == ()
