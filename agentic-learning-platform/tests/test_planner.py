import pytest
from pydantic import ValidationError

from app.agents.planner.schemas import (
    BuildInput, BuildRequest, FamiliarityInput, FamiliarityQuestion, FamiliarityRequest,
    GoalInput, PreviewRequest, Recommendations, ReviewInput, ReviewRequest, ReplanInput, ReplanRequest,
)
from app.contracts.common import References
from app.contracts.events import Evidence
from app.contracts.models import CurriculumProposal

from .component_fixtures import ARCHITECTURE, CONTRACTS, PLAN, PROPOSAL


def test_preview_and_publish_candidate(planner):
    request = PreviewRequest(
        request_id="preview", action="preview_goal", references=References(preview_id="p1"),
        payload=GoalInput(goal=PROPOSAL.goal),
    )
    preview = planner.preview_goal(request)
    assert preview.matches(request)
    build = BuildRequest(
        request_id="build", action="build_curriculum", references=request.references,
        payload=BuildInput(preview=preview.output, selected_direction=PROPOSAL.direction),
    )
    result = planner.build_curriculum(build)
    assert result.matches(build)
    assert [course.id for course in result.output.courses] == [CONTRACTS.id, ARCHITECTURE.id]
    assert result.output.prerequisites[0].upstream_objective_ids == ("spec_parts",)
    assert "version" not in result.output.model_dump()


def test_plan_rejects_cyclic_prerequisites_and_uncovered_outcomes():
    route = PROPOSAL.model_dump()
    reversed_edge = dict(route["prerequisites"][0], upstream_course_id=ARCHITECTURE.id,
                         downstream_course_id=CONTRACTS.id, upstream_objective_ids=("justify_choice",))
    with pytest.raises(ValidationError, match="acyclic"):
        CurriculumProposal.model_validate(dict(route, prerequisites=(*route["prerequisites"], reversed_edge)))
    route["courses"][0]["outcomes"] += (dict(id="extra", statement="Uncovered"),)
    with pytest.raises(ValidationError, match="cover every"):
        CurriculumProposal.model_validate(route)


def test_familiarity_budget_and_scoped_review(planner):
    refs = References(curriculum_version=1, course_id=CONTRACTS.id)
    initial = FamiliarityRequest(
        request_id="familiarity", action="check_familiarity", references=refs,
        payload=FamiliarityInput(curriculum=PLAN, course_id=CONTRACTS.id, remaining_prompt_budget=1),
    )
    assert isinstance(planner.check_familiarity(initial).output, FamiliarityQuestion)
    done = initial.model_copy(update={"payload": initial.payload.model_copy(update={"remaining_prompt_budget": 0})})
    assert planner.check_familiarity(done).output == Recommendations()

    missed = Evidence(
        id="e1", kind="graded_assessment", origin_id="attempt-1", curriculum_version=1,
        course_id=CONTRACTS.id, objective_id="abstraction", status="partial", basis="Explain the guarantee.",
    )
    review = ReviewRequest(
        request_id="review", action="recommend_review", references=refs,
        payload=ReviewInput(curriculum=PLAN, course_id=CONTRACTS.id, evidence=(missed,), assignment=()),
    )
    recommendation, = planner.recommend_review(review).output.recommendations
    assert (recommendation.objective_ids, recommendation.evidence_refs) == (("abstraction",), ("e1",))

    replan = ReplanRequest(
        request_id="replan", action="replan_curriculum", references=References(curriculum_version=1),
        payload=ReplanInput(curriculum=PLAN, reason="Learner requests a revised route"),
    )
    result = planner.replan_curriculum(replan)
    assert result.matches(replan)
    assert result.output.rationale == replan.payload.reason
