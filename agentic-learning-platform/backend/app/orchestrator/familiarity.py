"""Run bounded, optional familiarity without treating it as course completion."""

from pydantic import Field, model_validator

from ..agents.learning_context.agent import append_evidence
from ..agents.planner.agent import Planner
from ..agents.planner.schemas import (
    FamiliarityAnswer, FamiliarityInput, FamiliarityQuestion, FamiliarityRequest, FamiliarityResult,
    Recommendations,
)
from ..contracts.common import Contract, References
from ..contracts.events import Evidence
from ..contracts.models import Course, PublishedCurriculum, StudyRecommendation
from .orchestrator import TeachingSession

PROMPT_LIMIT = 2
FALLBACK = "Familiarity could not safely change the assignment. Continue with the planned study."


class FamiliarityReply(Contract):
    question_id: str | None = Field(default=None, min_length=1)
    answer: str | None = Field(default=None, min_length=1, max_length=4000)
    continue_as_planned: bool = False

    @model_validator(mode="after")
    def choose_one(self):
        if self.continue_as_planned:
            if self.question_id is not None or self.answer is not None:
                raise ValueError("Choose either to answer or to start as planned")
        elif self.question_id is None or self.answer is None or not self.answer.strip():
            raise ValueError("Provide the question ID and answer, or choose to start as planned")
        return self


def record_answer(session: TeachingSession, question: FamiliarityQuestion, answer: str) -> TeachingSession:
    origin = f"{session.context.session_id}:{question.id}"
    evidence = tuple(
        Evidence(
            id=f"{origin}:{objective_id}", kind="self_report", origin_id=origin,
            curriculum_version=session.context.curriculum_version, course_id=session.context.course_id,
            objective_id=objective_id, status="reported", basis=answer,
        )
        for objective_id in question.objective_ids
    )
    return session.model_copy(update={"context": append_evidence(session.context, evidence)})


def run_familiarity(
    planner: Planner, request_id: str, session: TeachingSession, curriculum: PublishedCurriculum,
    answer: FamiliarityAnswer | None = None,
) -> TeachingSession:
    course = next(c for c in curriculum.proposal.courses if c.id == session.context.course_id)
    evidence = tuple(
        entry for entry in session.context.evidence
        if entry.curriculum_version == curriculum.version and entry.course_id == course.id
        and entry.objective_id in course.mandatory_ids
        and entry.kind in ("self_report", "graded_assessment")
    )
    budget = PROMPT_LIMIT - len(session.familiarity_question_ids)
    request = FamiliarityRequest(
        request_id=request_id, action="check_familiarity",
        references=References(curriculum_version=curriculum.version, course_id=course.id,
                              session_id=session.context.session_id),
        payload=FamiliarityInput(curriculum=curriculum, course_id=course.id, evidence=evidence,
                                 answer=answer, remaining_prompt_budget=budget,
                                 question=session.familiarity_question if answer is not None else None),
    )
    try:
        raw = planner.check_familiarity(request)
        if not isinstance(raw, FamiliarityResult):
            raise ValueError("Planner did not return a familiarity report")
        report = FamiliarityResult.model_validate_json(raw.model_dump_json())
        if not report.matches(request) or report.issue is not None:
            return as_planned(session, FALLBACK)
        if isinstance(report.output, FamiliarityQuestion):
            question = report.output
            ids = set(question.objective_ids)
            if (
                budget == 0 or question.id in session.familiarity_question_ids
                or not question.id.strip() or not question.prompt.strip() or not ids <= course.mandatory_ids
                or len(ids) != len(question.objective_ids)
                or (answer is not None and len(ids) != 1)
            ):
                return as_planned(session, FALLBACK)
            return session.model_copy(update={
                "familiarity_question": question,
                "familiarity_question_ids": (*session.familiarity_question_ids, question.id),
            })
        if isinstance(report.output, Recommendations):
            return apply_recommendations(session, course, report.output, evidence)
    except (TimeoutError, ValueError):
        pass
    return as_planned(session, FALLBACK)


def apply_recommendations(
    session: TeachingSession, course: Course, result: Recommendations, evidence: tuple[Evidence, ...],
) -> TeachingSession:
    by_id = {
        entry.id: entry for entry in evidence
        if entry.kind == "self_report" or entry.status == "demonstrated"
    }
    skip = set()
    keep = set()
    for item in result.recommendations:
        objectives = set(item.objective_ids)
        if item.course_id != course.id or not objectives <= course.mandatory_ids:
            return as_planned(session, FALLBACK)
        if item.action != "skip_instruction":
            keep.update(objectives)
            continue
        supporting = {by_id[ref].objective_id for ref in item.evidence_refs if ref in by_id}
        if all(ref in by_id for ref in item.evidence_refs) and objectives <= supporting:
            skip.update(objectives)

    skipped = tuple(o.id for o in course.objectives if o.id in skip - keep)
    if not skipped:
        return as_planned(session)
    remaining = tuple(o for o in course.objectives if o.id in course.mandatory_ids and o.id not in skipped)
    assignment = (StudyRecommendation(
        course_id=course.id, objective_ids=tuple(o.id for o in remaining),
        action="study", reason="Study the required objectives not skipped by familiarity.",
    ),) if remaining else ()
    return session.model_copy(update={
        "assignment": assignment, "objective": remaining[0] if remaining else None,
        "assignment_revision": session.assignment_revision + 1, "familiarity_question": None,
        "skipped_instruction_objective_ids": skipped,
        "familiarity_note": "Skipped instruction still counts toward the normal course completion assessment.",
    })


def as_planned(session: TeachingSession, note: str | None = None) -> TeachingSession:
    return session.model_copy(update={"familiarity_question": None, "familiarity_note": note})
