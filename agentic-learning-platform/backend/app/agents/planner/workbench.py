"""Fixed preview and curriculum for the local learner workbench."""

from .schemas import (
    BuildRequest, BuildResult, FamiliarityRequest, FamiliarityResult, GoalPreview,
    PreviewRequest, PreviewResult, ReplanRequest, ReplanResult, ReviewRequest, ReviewResult,
)
from ...contracts.common import Issue, WorkerRequest
from ...seed_curriculum import PROPOSAL


def echo(request: WorkerRequest) -> dict:
    return dict(request_id=request.request_id, action=request.action, references=request.references)


class WorkbenchPlanner:
    def preview_goal(self, request: PreviewRequest) -> PreviewResult:
        return PreviewResult(**echo(request), output=GoalPreview(
            goal=request.payload.goal, interpreted_direction=PROPOSAL.direction,
            milestones=(PROPOSAL.milestones[0].description,),
        ))

    def build_curriculum(self, request: BuildRequest) -> BuildResult:
        return BuildResult(**echo(request), output=PROPOSAL.model_copy(update={
            "goal": request.payload.preview.goal, "direction": request.payload.selected_direction,
        }))

    def check_familiarity(self, request: FamiliarityRequest) -> FamiliarityResult:
        return FamiliarityResult(**echo(request), issue=Issue(code="unavailable", reason="Familiarity is pending"))

    def recommend_review(self, request: ReviewRequest) -> ReviewResult:
        return ReviewResult(**echo(request), issue=Issue(code="unavailable", reason="Review is pending"))

    def replan_curriculum(self, request: ReplanRequest) -> ReplanResult:
        return ReplanResult(**echo(request), issue=Issue(code="unavailable", reason="Replan is pending"))
