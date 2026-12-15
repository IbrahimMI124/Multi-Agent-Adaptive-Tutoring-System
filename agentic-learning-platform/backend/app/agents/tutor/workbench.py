"""Synthetic practice turns for the local learner workbench."""

from .schemas import AdvisoryAction, Exercise, Observation, TeachOutput, TeachRequest, TeachResult

ACTIVITIES = {
    "spec_parts": (
        "Separate the caller's obligations from the guarantee.",
        "Who must satisfy the condition before the call?",
        "Worked example: a caller must pass a nonempty list. A valid call to first returns its first element. "
        "The required input is the precondition and the guaranteed result is the postcondition.",
        "For a function that accepts a nonzero divisor and returns a quotient, name its precondition and postcondition.",
        "What has to be true before the function can run?",
    ),
    "abstraction": (
        "Distinguish the public contract from internal details.",
        "What can callers rely on when the implementation behind an interface changes?",
        "Worked example: a cache still promises to return a stored value when it moves from memory to disk. "
        "The stored-value behavior is public and the storage mechanism is internal.",
        "Which promise should stay the same if a queue switches from a list to a ring buffer?",
        "Which behavior could a caller observe without reading the implementation?",
    ),
    "justify_choice": (
        "State the main constraint and a consequence of each choice.",
        "Which trade-off would you accept to meet a strict latency budget?",
        "Worked example: batching writes reduces request overhead and adds delay. For urgent alerts, "
        "I would send each alert promptly and accept the extra overhead.",
        "For a reporting service with flexible latency and high volume, justify batching or immediate writes.",
        "Which constraint matters most for the decision, and how could you measure it?",
    ),
}

OPENING_LESSONS = {
    "spec_parts": """## A contract divides responsibility

An interface lets a caller use an operation without inspecting how it works. Its contract
defines what the caller must establish and what the operation promises in return. A
**precondition** is an obligation before the call. A **postcondition** describes a result
or observable state after the operation, assuming the precondition held.

## Worked example

Imagine a function `first(values)` that returns the first value. The caller must supply a
nonempty list. Once the caller has done that, the function must return the first element.
With `[7, 4]`, returning `4` would break the guarantee. With an empty list, this particular
contract promises no result. A different contract could promise an explicit error for
empty input, which would change what callers can depend on.

To interpret a new interface, identify who controls each condition, when it must hold,
and what a caller can observe afterward.""",
    "abstraction": """## A public promise can survive a redesign

An interface exposes behavior that callers rely on. Implementation details specify how
that behavior is achieved. A clear interface makes it possible to change those details
without requiring each caller to change its code.

## Worked example

Suppose a queue promises to return items in arrival order. A caller adds a red item and
then a blue one. Whenever the caller retrieves the next item, the red item must come out
first. A linked list and a ring buffer can both honor this promise. A caller can test the
order without knowing which representation the queue uses.

Now consider a performance requirement. If the contract explicitly guarantees that adding
an item takes bounded time, a representation change must preserve that guarantee too.
The boundary comes from what the interface promises, including any stated performance
constraints.""",
    "justify_choice": """## Tie the decision to a measurable constraint

An architectural trade-off compares designs against a goal. Start with the quality attribute
that matters in context, such as latency, reliability, or cost. Then describe a scenario that
makes the attribute observable.

## Worked example

A service sends urgent alerts as they arrive. One design sends each alert immediately.
Another batches alerts for one second before sending. Batching reduces request overhead, but
the first alert in a batch waits up to about one second before transmission even starts.
If the service must deliver an alert within 300 milliseconds, batching at that interval
cannot satisfy the timing requirement. Immediate sends use more requests, so we would
measure whether that cost fits the expected traffic.

A trade-off statement is stronger when it names the workload, the target, the consequence
of each design, and the measurement that could change the decision.""",
}


INDEPENDENT_TASKS = {
    "spec_parts": (
        "A lookup accepts a valid index and returns the value at that index. "
        "Explain what the caller must establish and what the function promises.",
        (("caller",), ("index",), ("value",)),
    ),
    "abstraction": (
        "An API changes its transport from HTTP to a local socket. "
        "What can callers rely on if its public contract is preserved? Explain.",
        (("contract",), ("behavior", "behaviour"), ("implementation", "transport")),
    ),
    "justify_choice": (
        "A mobile app can write offline and sync later or wait for each server reply. "
        "Explain which option you would choose when connectivity is intermittent.",
        (("offline",), ("sync",), ("delay", "conflict", "stale", "connectivity")),
    ),
}


class WorkbenchTutor:
    def teach_turn(self, request: TeachRequest) -> TeachResult:
        turn = request.payload
        objective_id = turn.objective.id
        observations = ()
        pending = turn.pending_exercise
        attempt = turn.learner_input
        message = attempt.text.lower().replace("’", "'")
        unable_to_start = attempt.kind == "exercise_answer" and message.strip(" .!?") in {
            "i don't know", "i'm stuck", "i am stuck",
        }
        difficulty = unable_to_start or (
            attempt.kind == "message" and any(
                phrase in message for phrase in ("i'm stuck", "i am stuck", "don't understand", "still confused")
            )
        )
        advice = AdvisoryAction(action="practice", objective_ids=(objective_id,), reason="Exercise the current objective.")
        turn_id = request.references.turn_id
        assert turn_id is not None
        if attempt.kind == "exercise_answer" and pending is not None and not unable_to_start:
            history = pending.assistance_history
            assistance = "worked_example" if "worked_example" in history else "hinted" if history else "independent"
            probe = INDEPENDENT_TASKS.get(objective_id)
            demonstrated = (
                assistance == "independent" and probe is not None and pending.prompt == probe[0]
                and all(any(word in message for word in group) for group in probe[1])
            )
            observations = (Observation(
                objective_id=objective_id, turn_id=turn_id, exercise_id=attempt.exercise_id,
                kind="demonstrated_practice" if demonstrated else "answered_practice",
                evidence="The response included the expected elements of the fixture task." if demonstrated
                else "The learner provided an explanation for the fixture exercise.",
                assistance=assistance,
            ),)
            reply = "Now explain the same distinction using a different example."
            pending = None
            if demonstrated:
                reply = "Your independent response addressed this practice task."
                advice = AdvisoryAction(
                    action="offer_next_objective", objective_ids=(objective_id,),
                    reason="Your independent response covered the main points of the practice task.",
                )
            elif history:
                reply, pending = self._practice(request, None, independent=True)
        elif attempt.different_approach or difficulty:
            reply = "Let's try a different approach next." if attempt.different_approach else (
                "Let's take this one step at a time. Which part is giving you trouble?"
            )
        elif (
            turn.strategy.id not in ("worked_example", "guided_questioning")
            and turn.context.evidence and turn.context.evidence[-1].assistance == "hinted"
        ):
            reply, pending = self._practice(request, pending, independent=True)
        else:
            reply, pending = self._practice(request, pending)
            if attempt.kind == "start" and turn.strategy.id == "guided_practice":
                reply = OPENING_LESSONS.get(objective_id, reply)

        if difficulty:
            observations = (*observations, Observation(
                objective_id=objective_id, turn_id=turn_id, kind="difficulty", evidence=attempt.text,
                exercise_id=attempt.exercise_id if unable_to_start else None,
            ))
        if attempt.different_approach or difficulty:
            selected = "guided_questioning" if turn.strategy.id == "worked_example" else "worked_example"
            if attempt.different_approach:
                if "example" in message:
                    selected = "worked_example"
                elif "question" in message:
                    selected = "guided_questioning"
                elif "practice" in message:
                    selected = "guided_practice"
            advice = AdvisoryAction(
                action="reconsider_strategy", objective_ids=(objective_id,), strategy_id=selected,
                reason="The learner requested a different approach." if attempt.different_approach
                else "The learner reported difficulty with the current objective.",
            )
        return TeachResult(
            request_id=request.request_id, action=request.action, references=request.references,
            output=TeachOutput(
                objective_id=objective_id, reply=reply, observations=observations, pending_exercise=pending,
                recommended_next_action=advice,
            ),
        )

    @staticmethod
    def _practice(request: TeachRequest, exercise: Exercise | None, *, independent: bool = False) -> tuple[str, Exercise]:
        turn = request.payload
        objective = turn.objective
        hint, prompt, example, example_prompt, question = ACTIVITIES.get(objective.id, (
            "Identify the relevant concept before answering.", objective.statement,
            "Worked example: identify the concept, apply it to one case, and check the result.",
            f"Apply the objective to a new case: {objective.statement}",
            "What information would you need to take the first step?",
        ))
        if independent:
            probe = INDEPENDENT_TASKS.get(objective.id)
            prompt = probe[0] if probe else example_prompt
            reply = "Try a new example independently before asking for another hint."
            assistance = None
        elif turn.strategy.id == "worked_example":
            reply, prompt, assistance = example, example_prompt, "worked_example"
        elif turn.strategy.id == "guided_questioning":
            reply, prompt, assistance = question, question, "hinted"
        else:
            reply, assistance = f"Try this practice exercise. Hint: {hint}", "hinted"
        if exercise is None:
            exercise = Exercise(
                id=f"{request.references.turn_id}-exercise", objective_id=objective.id,
                prompt=prompt, assistance_history=(assistance,) if assistance else (),
            )
        elif assistance is not None and assistance not in exercise.assistance_history:
            exercise = exercise.model_copy(update={"assistance_history": (*exercise.assistance_history, assistance)})
        return reply, exercise
