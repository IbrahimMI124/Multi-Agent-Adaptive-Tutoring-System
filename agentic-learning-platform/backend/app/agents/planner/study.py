"""Make course-entry and review recommendations from scoped learner evidence."""

import re

from ...contracts.common import Issue, References
from ...contracts.models import Objective, PublishedCurriculum, StudyRecommendation
from .schemas import FamiliarityQuestion, FamiliarityRequest, Recommendations, ReviewRequest

REVIEW_GUIDANCE = {
    "partial": "Practise the parts of this objective that the assessment feedback identified.",
    "not_demonstrated": "Review this objective and try a fresh practice task before verification.",
    "inconclusive": "Try a fresh practice task on this objective to clarify the assessment result.",
}


def _mandatory(curriculum: PublishedCurriculum, course_id: str, references: References) -> tuple[Objective, ...]:
    if (references.curriculum_version, references.course_id) != (curriculum.version, course_id):
        return ()
    return tuple(
        objective for course in curriculum.proposal.courses if course.id == course_id
        for objective in course.objectives if objective.priority == "mandatory"
    )


def _selection(answer: str, count: int) -> set[int] | None:
    text = " ".join(answer.casefold().split()).rstrip(".!? ")
    if count == 1:
        if text == "yes":
            return {1}
        if text == "no":
            return set()
    if text == "all":
        return set(range(1, count + 1))
    if text == "none":
        return set()
    if re.fullmatch(r"[1-9][0-9]*(?:(?:,\s*(?:and\s+)?|\s+and\s+)[1-9][0-9]*)*", text):
        selected = {int(number) for number in re.findall(r"[0-9]+", text)}
        if all(1 <= number <= count for number in selected):
            return selected
    return None


def check_familiarity(request: FamiliarityRequest) -> FamiliarityQuestion | Recommendations | Issue:
    payload = request.payload
    objectives = _mandatory(payload.curriculum, payload.course_id, request.references)
    if not objectives:
        return Issue(code="invalid_reference", reason="The published course is unavailable for familiarity.")
    if payload.answer is None:
        if not payload.remaining_prompt_budget:
            return Recommendations()
        if len(objectives) == 1:
            prompt = f"Can you already do this? {objectives[0].statement} Reply yes, no, or unsure."
        else:
            options = "\n".join(f"{number}. {objective.statement}" for number, objective in enumerate(objectives, 1))
            prompt = f"Which of these can you already do? Reply with the numbers, all, none, or unsure.\n{options}"
        return FamiliarityQuestion(
            id="course-entry-familiarity", prompt=prompt, objective_ids=tuple(o.id for o in objectives),
        )

    question = payload.question
    answer = payload.answer
    mandatory_ids = {objective.id for objective in objectives}
    if (
        question is None or question.id != answer.question_id or not request.references.session_id
        or not set(question.objective_ids) <= mandatory_ids
        or len(set(question.objective_ids)) != len(question.objective_ids)
    ):
        return Issue(code="invalid_reference", reason="The answer did not match the saved familiarity question.")
    selection = _selection(answer.answer, len(question.objective_ids))
    if selection is None:
        if not payload.remaining_prompt_budget:
            return Recommendations()
        focus = next(o for o in objectives if o.id == question.objective_ids[0])
        return FamiliarityQuestion(
            id=f"familiarity-clarify-{focus.id}",
            prompt=f"Can you already do this? {focus.statement} Reply yes, no, or unsure.",
            objective_ids=(focus.id,),
        )

    selected_ids = {question.objective_ids[number - 1] for number in selection}
    origin = f"{request.references.session_id}:{question.id}"
    return Recommendations(recommendations=tuple(
        StudyRecommendation(
            course_id=payload.course_id, objective_ids=(entry.objective_id,), action="skip_instruction",
            reason="You reported that you can already do this objective.", evidence_refs=(entry.id,),
        )
        for entry in payload.evidence
        if entry.kind == "self_report" and entry.status == "reported" and entry.origin_id == origin
        and (entry.curriculum_version, entry.course_id) == (payload.curriculum.version, payload.course_id)
        and entry.objective_id in selected_ids and entry.basis == answer.answer
    ))


def recommend_review(request: ReviewRequest) -> Recommendations | Issue:
    payload = request.payload
    objectives = _mandatory(payload.curriculum, payload.course_id, request.references)
    attempt_id = request.references.attempt_id
    if not objectives or not attempt_id:
        return Issue(code="invalid_reference", reason="The assessed course or attempt is unavailable for review.")
    gaps = {
        entry.objective_id: entry for entry in payload.evidence
        if entry.kind == "graded_assessment" and entry.origin_id == attempt_id
        and (entry.curriculum_version, entry.course_id) == (payload.curriculum.version, payload.course_id)
        and entry.status in REVIEW_GUIDANCE
    }
    return Recommendations(recommendations=tuple(
        StudyRecommendation(
            course_id=payload.course_id, objective_ids=(objective.id,), action="review",
            reason=REVIEW_GUIDANCE[gaps[objective.id].status], evidence_refs=(gaps[objective.id].id,),
        )
        for objective in objectives if objective.id in gaps
    ))
