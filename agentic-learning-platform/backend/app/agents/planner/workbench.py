"""Preview and publish the seeded software architecture course sequence."""

import re

from .schemas import (
    BuildRequest, BuildResult, FamiliarityQuestion, FamiliarityRequest, FamiliarityResult, GoalPreview, Recommendations,
    PreviewRequest, PreviewResult, ReplanProposal, ReplanRequest, ReplanResult, ReviewRequest, ReviewResult,
)
from ...contracts.common import Issue, WorkerRequest
from ...contracts.models import StudyRecommendation
from ...seed_curriculum import CONTRACTS, PROPOSAL


DEMO_GOAL = re.compile(
    r"(?:(?:i want to |i would like to )?(?:learn(?: about)?|study|understand) )?"
    r"(?:software architecture(?: foundations)?|(?:design )?(?:reliable )?software interfaces|"
    r"interface contracts|(?:software )?architecture trade ?offs)"
    r"(?: preview a learning plan(?: for me)?)?"
)
DEMO_SCOPE_ISSUE = Issue(
    code="insufficient_coverage",
    reason="The default demo Planner only covers software architecture foundations. "
           "Try “Learn software architecture” or ask the operator to configure a Planner with approved material for your topic.",
)


def supports_demo_goal(text: str) -> bool:
    normalized = " ".join(re.findall(r"[a-z0-9]+", text.casefold()))
    return DEMO_GOAL.fullmatch(normalized) is not None


def supports_demo_preview(preview: GoalPreview) -> bool:
    return supports_demo_goal(preview.goal) and preview.interpreted_direction == PROPOSAL.direction


def echo(request: WorkerRequest) -> dict:
    return dict(request_id=request.request_id, action=request.action, references=request.references)


class WorkbenchPlanner:
    def preview_goal(self, request: PreviewRequest) -> PreviewResult:
        if not all(supports_demo_goal(text) for text in (request.payload.goal, *request.payload.clarifications)):
            return PreviewResult(**echo(request), issue=DEMO_SCOPE_ISSUE)
        return PreviewResult(**echo(request), output=GoalPreview(
            goal=request.payload.goal, interpreted_direction=PROPOSAL.direction,
            milestones=(PROPOSAL.milestones[0].description,),
        ))

    def build_curriculum(self, request: BuildRequest) -> BuildResult:
        if not supports_demo_preview(request.payload.preview) or request.payload.selected_direction != PROPOSAL.direction:
            return BuildResult(**echo(request), issue=DEMO_SCOPE_ISSUE)
        return BuildResult(**echo(request), output=PROPOSAL.model_copy(update={
            "goal": request.payload.preview.goal, "direction": request.payload.selected_direction,
        }))

    def check_familiarity(self, request: FamiliarityRequest) -> FamiliarityResult:
        payload = request.payload
        if payload.course_id != CONTRACTS.id:
            return FamiliarityResult(**echo(request), output=Recommendations())
        if payload.answer is None:
            question = FamiliarityQuestion(
                id="known-objectives", objective_ids=("spec_parts", "abstraction"),
                prompt="Which can you already explain: preconditions and postconditions, interface abstraction, both, or neither?",
            )
            return FamiliarityResult(**echo(request), output=question)

        normalized = " ".join(re.sub(r"[^a-z0-9]+", " ", payload.answer.answer.lower()).split())
        if payload.answer.question_id == "known-objectives":
            choices = {
                "preconditions": ("spec_parts",),
                "preconditions and postconditions": ("spec_parts",),
                "abstraction": ("abstraction",),
                "interface abstraction": ("abstraction",),
                "both": ("spec_parts", "abstraction"),
                "neither": (),
            }
            if normalized not in choices and payload.remaining_prompt_budget:
                question = FamiliarityQuestion(
                    id="preconditions-followup", objective_ids=("spec_parts",),
                    prompt="Can you already explain the difference between a precondition and a postcondition? Answer yes or no.",
                )
                return FamiliarityResult(**echo(request), output=question)
            skipped = choices.get(normalized, ())
        else:
            skipped = ("spec_parts",) if payload.answer.question_id == "preconditions-followup" and normalized == "yes" else ()

        # Cite only the saved self-report for the matching answer and objective.
        latest = {
            e.objective_id: e.id for e in payload.evidence
            if e.kind == "self_report" and e.basis == payload.answer.answer
        }
        return FamiliarityResult(**echo(request), output=Recommendations(recommendations=tuple(
            StudyRecommendation(
                course_id=payload.course_id, objective_ids=(objective_id,), action="skip_instruction",
                reason="The learner reports being able to explain this objective.",
                evidence_refs=(latest[objective_id],),
            )
            for objective_id in skipped if objective_id in latest
        )))

    def recommend_review(self, request: ReviewRequest) -> ReviewResult:
        return ReviewResult(**echo(request), issue=Issue(code="unavailable", reason="Review is pending"))

    def replan_curriculum(self, request: ReplanRequest) -> ReplanResult:
        proposal = request.payload.curriculum.proposal
        preview = request.payload.updated_preview
        if preview is not None:
            if not supports_demo_preview(preview):
                return ReplanResult(**echo(request), issue=DEMO_SCOPE_ISSUE)
            proposal = proposal.model_copy(update={"goal": preview.goal, "direction": preview.interpreted_direction})
        return ReplanResult(**echo(request), output=ReplanProposal(
            proposal=proposal, rationale="The workbench keeps its seeded syllabus in the replacement version.",
        ))
