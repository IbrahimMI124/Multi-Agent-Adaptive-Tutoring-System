"""Ground one teaching turn in the published objective and approved material."""

from typing import Literal

from pydantic import Field, TypeAdapter

from ...contracts.common import Contract, Issue
from ...contracts.events import Assistance, SourceUse
from ...contracts.models import SourceReference
from ...services.knowledge_service import MaterialQuery, TeachingLibrary
from ...services.llm_service import ModelUnavailable, StructuredModel
from .prompts import TEACH_TURN
from .schemas import (
    AdvisoryAction, Exercise, NextTutorAction, Observation, PracticeHelp, TeachInput,
    TeachOutput, TeachRequest, TeachResult,
)


class PracticeDraft(Contract):
    prompt: str | None = Field(default=None, pattern=r"\S")
    help: PracticeHelp | None = None


class ObservationDraft(Contract):
    kind: Literal["demonstrated_practice", "answered_practice", "difficulty", "misconception", "learner_preference"]
    evidence: str = Field(pattern=r"\S", max_length=280)


class AdviceDraft(Contract):
    action: NextTutorAction
    reason: str = Field(pattern=r"\S")
    strategy_id: Literal["guided_practice", "guided_questioning", "worked_example"] | None = None


class TurnDraft(Contract):
    reply: str = Field(pattern=r"\S")
    instructional: bool = True
    source_ids: tuple[str, ...] = ()
    practice: PracticeDraft | None = None
    observations: tuple[ObservationDraft, ...] = ()
    advice: AdviceDraft


class CoverageGap(Contract):
    coverage_gap: Literal[True]


TeachingDraft = TypeAdapter(TurnDraft | CoverageGap)


class GroundedTutor:
    def __init__(self, model: StructuredModel, library: TeachingLibrary):
        self.model = model
        self.library = library

    def teach_turn(self, request: TeachRequest) -> TeachResult:
        turn = request.payload
        objective = turn.objective
        envelope = dict(request_id=request.request_id, action=request.action, references=request.references)

        def issue(code: str, reason: str, *, retryable: bool = False) -> TeachResult:
            return TeachResult(**envelope, issue=Issue(
                code=code, reason=reason, affected_refs=(objective.id,), retryable=retryable,
            ))

        refs = request.references
        if not refs.turn_id or not all((refs.curriculum_version, refs.course_id, refs.session_id,
                    objective.statement.strip(), turn.strategy.id.strip(), turn.strategy.instructions.strip())):
            return issue("missing_input", "Teaching requires turn references, an objective, and strategy instructions.")
        if not _matches_scope(request):
            return issue("invalid_reference", "The objective, context, or exercise is outside the active assignment.")

        approved = {source.source_id: source for source in (turn.approved_sources or objective.sources)}
        if not approved:
            return issue("target_ungrounded", "Add approved teaching sources to the published objective.")
        try:
            material = self.library.lookup(MaterialQuery(
                subject_tags=objective.topic_ids, topic=objective.statement, depth=objective.depth,
                source_ids=tuple(approved), source_references=tuple(approved.values()),
            ))
        except (TimeoutError, OSError):
            return issue("unavailable", "The teaching library is unavailable. Retry this turn.", retryable=True)
        if material.status == "unavailable":
            return issue("unavailable", "The teaching library is unavailable. Retry this turn.", retryable=True)

        excerpts = {}
        material_kinds: dict[str, SourceUse] = {}
        for item in material.materials:
            source_id = item.source.source_id
            if approved.get(source_id) != item.source:
                continue
            excerpt = (item.permitted_excerpt or "").strip()
            summary = (item.coverage_summary or "").strip()
            if excerpt:
                excerpts[source_id] = excerpt
                material_kinds[source_id] = "approved excerpt"
            elif item.coverage_level == "topic" and summary and source_id not in excerpts:
                excerpts[source_id] = summary
                material_kinds[source_id] = {
                    "web_page": "public page excerpt", "web_snippet": "web search excerpt",
                    "catalogue": "approved catalogue summary",
                }[item.material_kind]
        if material.status != "found" or not excerpts:
            return issue("target_ungrounded", "No approved teaching material matches this objective.")

        try:
            draft_input = {**_model_input(turn, excerpts), "material_kinds": material_kinds}
            raw = self.model.generate(TEACH_TURN, draft_input, TeachingDraft.json_schema())
            lines = raw.strip().splitlines()
            if len(lines) >= 3 and lines[0].lower() in ("```json", "```") and lines[-1] == "```":
                raw = "\n".join(lines[1:-1])
            draft = TeachingDraft.validate_json(raw)
            if isinstance(draft, CoverageGap):
                return issue("target_ungrounded", "The approved material does not cover the requested instruction.")
            if any(source_id not in excerpts for source_id in draft.source_ids):
                raise ValueError("Tutor cited material outside the approved excerpts")
            output = _validated_output(turn, refs.turn_id, draft, tuple(
                approved[source_id] for source_id in dict.fromkeys(draft.source_ids)
            ), material_kinds)
        except TimeoutError:
            return issue("unavailable", "The Tutor model timed out. Retry this turn.", retryable=True)
        except ModelUnavailable as exc:
            return issue("unavailable", "The Tutor model is unavailable.", retryable=exc.retryable)
        except ValueError:
            return issue("invalid_output", "The Tutor model returned an invalid turn. Retry this turn.", retryable=True)
        return TeachResult(**envelope, output=output)


def _matches_scope(request: TeachRequest) -> bool:
    turn = request.payload
    refs = request.references
    objective = turn.objective
    pending = turn.pending_exercise
    summary = turn.context.summary
    return (
        refs.course_id == objective.course_id
        and any(
            assignment.course_id == refs.course_id and objective.id in assignment.objective_ids
            and assignment.action in ("study", "review") for assignment in turn.assignment
        )
        and (pending is None or pending.objective_id == objective.id)
        and (turn.learner_input.kind != "exercise_answer"
             or (pending is not None and turn.learner_input.exercise_id == pending.id))
        and all(
            e.course_id == refs.course_id and e.curriculum_version == refs.curriculum_version
            and e.objective_id == objective.id for e in turn.context.evidence
        )
        and all(t.objective_id == objective.id for t in turn.context.recent_turns)
        and (summary is None or (
            summary.session_id == refs.session_id and summary.objective_id in (None, objective.id)
        ))
    )


def _model_input(turn: TeachInput, excerpts: dict[str, str]) -> dict:
    objective = turn.objective
    pending = turn.pending_exercise
    return {
        "objective": objective.model_dump(mode="json", include={"statement", "depth", "demonstration"}),
        "strategy": turn.strategy.model_dump(mode="json"),
        "preferences": turn.context.preferences.model_dump(mode="json"),
        "evidence": [
            entry.model_dump(mode="json", include={"kind", "status", "basis", "assistance"})
            for entry in turn.context.evidence
        ],
        "summary": turn.context.summary.text if turn.context.summary else None,
        "recent_turns": [
            previous.model_dump(mode="json", include={"learner_input", "reply"})
            for previous in turn.context.recent_turns
        ],
        "learner_input": turn.learner_input.model_dump(mode="json", exclude={"exercise_id"}),
        "pending_exercise": pending.model_dump(mode="json", exclude={"id", "objective_id"}) if pending else None,
        "remediation_feedback": (
            turn.remediation.feedback if turn.remediation and objective.id in turn.remediation.missed_objective_ids
            else None
        ),
        "materials": excerpts,
    }


def _validated_output(
    turn: TeachInput, turn_id: str, draft: TurnDraft, sources: tuple[SourceReference, ...],
    material_kinds: dict[str, SourceUse],
) -> TeachOutput:
    objective_id = turn.objective.id
    submitted = turn.pending_exercise if turn.learner_input.kind == "exercise_answer" else None
    if draft.instructional and not sources:
        raise ValueError("An instructional turn requires source references")
    if not draft.instructional and (turn.learner_input.kind != "message" or draft.practice is not None or any(
        observation.kind not in ("difficulty", "learner_preference") for observation in draft.observations
    )):
        raise ValueError("Only conversational messages can omit instruction")

    evidence_text = " ".join(turn.learner_input.text.split())
    assistance = _assistance(submitted)
    observations = []
    for item in draft.observations:
        if " ".join(item.evidence.split()) not in evidence_text or (
            item.kind in ("demonstrated_practice", "answered_practice") and submitted is None
        ) or (
            turn.learner_input.kind == "start" and item.kind != "learner_preference"
        ):
            raise ValueError("The observation needs evidence from the learner's current input")
        observations.append(Observation(
            objective_id=objective_id, turn_id=turn_id, exercise_id=submitted.id if submitted else None,
            kind=item.kind, evidence=item.evidence, assistance=assistance,
        ))

    practice = _pending_exercise(turn.pending_exercise, draft.practice, submitted is not None, objective_id, turn_id)
    advice = draft.advice
    demonstrated = any(item.kind == "demonstrated_practice" for item in observations)
    if submitted is not None and demonstrated and submitted.assistance_history and (
        practice is None or practice.id == submitted.id or practice.assistance_history
    ):
        raise ValueError("Assisted success needs a new unaided practice task")
    if advice.action == "offer_next_objective" and (
        practice is not None or assistance != "independent" or not demonstrated
    ):
        raise ValueError("Moving on needs a completed, unaided practice demonstration")
    if advice.action == "reconsider_strategy" and not (
        turn.learner_input.different_approach or any(item.kind == "difficulty" for item in observations)
    ):
        raise ValueError("Reconsidering a strategy needs a learner request or evidence of difficulty")
    if advice.strategy_id is not None and (
        advice.action != "reconsider_strategy" or advice.strategy_id == turn.strategy.id
    ):
        raise ValueError("A proposed strategy must be a change")

    return TeachOutput(
        objective_id=objective_id, reply=draft.reply.strip(), source_references=sources,
        source_use={source.source_id: material_kinds[source.source_id] for source in sources},
        observations=tuple(observations), pending_exercise=practice,
        recommended_next_action=AdvisoryAction(
            action=advice.action, objective_ids=(objective_id,), reason=advice.reason.strip(), strategy_id=advice.strategy_id,
        ),
    )


def _assistance(exercise: Exercise | None) -> Assistance | None:
    if exercise is None:
        return None
    if "worked_example" in exercise.assistance_history:
        return "worked_example"
    return "hinted" if exercise.assistance_history else "independent"


def _pending_exercise(
    pending: Exercise | None, practice: PracticeDraft | None, answered: bool, objective_id: str, turn_id: str,
) -> Exercise | None:
    if practice is None:
        return None if answered else pending
    if practice.prompt is None:
        if pending is None:
            raise ValueError("There is no exercise to continue")
        if practice.help is None or practice.help in pending.assistance_history:
            return pending
        return pending.model_copy(update={"assistance_history": (*pending.assistance_history, practice.help)})
    if pending is not None and (
        not answered or " ".join(practice.prompt.casefold().split()) == " ".join(pending.prompt.casefold().split())
    ):
        raise ValueError("New practice requires a new prompt and no unanswered exercise")
    return Exercise(
        id=f"{turn_id}-exercise", objective_id=objective_id, prompt=practice.prompt.strip(),
        assistance_history=(practice.help,) if practice.help else (),
    )
