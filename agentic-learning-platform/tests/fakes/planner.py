from app.agents.planner.schemas import (
    BuildResult, FamiliarityQuestion, FamiliarityResult, GoalPreview, PreviewResult,
    Recommendations, ReplanProposal, ReplanResult, ReviewResult,
)
from app.contracts.models import StudyRecommendation

from ..component_fixtures import PROPOSAL
from . import envelope


class FixturePlanner:
    def preview_goal(self, request):
        return PreviewResult(**envelope(request), output=GoalPreview(
            goal=request.payload.goal, interpreted_direction=PROPOSAL.direction,
            milestones=(PROPOSAL.milestones[0].description,),
        ))

    def build_curriculum(self, request):
        return BuildResult(**envelope(request), output=PROPOSAL.model_copy(update={
            "goal": request.payload.preview.goal, "direction": request.payload.selected_direction,
        }))

    def check_familiarity(self, request):
        if request.payload.answer is None and request.payload.remaining_prompt_budget:
            return FamiliarityResult(**envelope(request), output=FamiliarityQuestion(
                id="familiarity-1", prompt="What do you already know about interface contracts?",
                objective_ids=("spec_parts",),
            ))
        return FamiliarityResult(**envelope(request), output=Recommendations())

    def recommend_review(self, request):
        return ReviewResult(**envelope(request), output=Recommendations(recommendations=tuple(
            StudyRecommendation(
                course_id=request.payload.course_id, objective_ids=(entry.objective_id,),
                action="review", reason=entry.basis, evidence_refs=(entry.id,),
            )
            for entry in request.payload.evidence
            if entry.kind == "graded_assessment" and entry.objective_id
            and entry.status in ("not_demonstrated", "partial")
        )))

    def replan_curriculum(self, request):
        proposed = request.payload.curriculum.proposal
        if request.payload.updated_preview:
            proposed = proposed.model_copy(update={
                "goal": request.payload.updated_preview.goal,
                "direction": request.payload.updated_preview.interpreted_direction,
            })
        return ReplanResult(**envelope(request), output=ReplanProposal(
            proposal=proposed, rationale=request.payload.reason,
        ))
