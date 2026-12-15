"""Generate, ground, and validate candidate plans before publication."""

from collections.abc import Callable
from typing import TypeVar

from pydantic import TypeAdapter

from ...contracts.common import Issue, WorkerRequest, WorkerResult
from ...contracts.models import CurriculumProposal, SourceReference
from ...services.knowledge_service import Material, MaterialQuery, TeachingLibrary
from ...services.llm_service import ModelUnavailable, StructuredModel
from .drafts import CoverageGap, PreviewDirection, RouteDraft, resolve_route
from .prompts import BUILD_ROUTE, PREVIEW_GOAL
from .schemas import (
    BuildRequest, BuildResult, Clarification, FamiliarityRequest, FamiliarityResult, GoalPreview,
    PreviewRequest, PreviewResult, ReplanProposal, ReplanRequest, ReplanResult, ReviewRequest, ReviewResult,
)
from .study import check_familiarity, recommend_review

RESEARCH_PASSES = 2

PreviewDraft = TypeAdapter(PreviewDirection | Clarification)
PlanningDraft = TypeAdapter(RouteDraft | CoverageGap)
Result = TypeVar("Result", bound=WorkerResult)


class GroundedPlanner:
    def __init__(self, model: StructuredModel, library: TeachingLibrary | None, catalogue: MaterialQuery | None = None):
        self.model = model
        self.library = library
        self.catalogue = catalogue

    def preview_goal(self, request: PreviewRequest) -> PreviewResult:
        def interpret():
            draft = PreviewDraft.validate_json(self.model.generate(
                PREVIEW_GOAL,
                {
                    **request.payload.model_dump(mode="json"),
                    "source_scope": self.catalogue.topic if self.catalogue else "Discover sources for the learner's goal",
                },
                PreviewDraft.json_schema(),
            ))
            if isinstance(draft, Clarification):
                if not draft.question.strip():
                    raise ValueError("Missing clarification question")
                return draft
            return GoalPreview(goal=request.payload.goal, **draft.model_dump())

        return self._run(request, PreviewResult, interpret)

    def build_curriculum(self, request: BuildRequest) -> BuildResult:
        def build():
            payload = request.payload
            preview = payload.preview
            if payload.selected_direction not in (preview.interpreted_direction, *preview.alternatives):
                return Issue(code="invalid_reference", reason="Choose an accepted direction from the goal preview.")
            route = self._route(
                preview.goal, payload.selected_direction, payload.approved_sources,
                {"milestones": preview.milestones},
            )
            return route if isinstance(route, Issue) else route[0]

        return self._run(request, BuildResult, build)

    def replan_curriculum(self, request: ReplanRequest) -> ReplanResult:
        def replan():
            payload = request.payload
            previous = payload.curriculum.proposal
            preview = payload.updated_preview
            route = self._route(
                preview.goal if preview else previous.goal,
                preview.interpreted_direction if preview else previous.direction,
                payload.approved_sources,
                {"previous_route": previous.model_dump(mode="json"), "reason": payload.reason,
                 "milestones": preview.milestones if preview else tuple(m.description for m in previous.milestones)},
            )
            if isinstance(route, Issue):
                return route
            proposal, rationale = route
            if rationale is None:
                raise ValueError("A replacement requires a rationale")
            return ReplanProposal(proposal=proposal, rationale=rationale)

        return self._run(request, ReplanResult, replan)

    def check_familiarity(self, request: FamiliarityRequest) -> FamiliarityResult:
        return self._run(request, FamiliarityResult, lambda: check_familiarity(request))

    def recommend_review(self, request: ReviewRequest) -> ReviewResult:
        return self._run(request, ReviewResult, lambda: recommend_review(request))

    def _route(
        self, goal: str, direction: str, requested: tuple[SourceReference, ...], context: dict,
    ) -> tuple[CurriculumProposal, str | None] | Issue:
        if self.library is None:
            return Issue(code="unavailable", reason="Web source discovery is not configured for the Planner.")
        source_ids = tuple(ref.source_id for ref in requested)
        if self.catalogue is None:
            topic = f"{goal[:140]}. {direction[:160]}" if direction.casefold() not in goal.casefold() else goal
            query = MaterialQuery(subject_tags=(), topic=topic, depth="analyze",
                                  related_topics=context.get("milestones", ()),
                                  source_ids=source_ids, source_references=requested)
        else:
            source_ids = source_ids or self.catalogue.source_ids
            query = self.catalogue.model_copy(update={"source_ids": source_ids})
        found = self.library.lookup(query)
        if found.status == "unavailable":
            return Issue(code="unavailable", reason="The teaching library is unavailable.", retryable=True)
        materials = {
            material.source.source_id: material for material in found.materials
            if (not source_ids or material.source.source_id in source_ids)
            and (material.coverage_summary or material.permitted_excerpt)
        }
        if found.status != "found" or not materials:
            return Issue(code="insufficient_coverage", reason="No teaching sources with usable coverage were found for this curriculum request.")
        draft = self._draft(goal, direction, context, materials)
        if isinstance(draft, CoverageGap) and draft.search_topics and not source_ids and self.catalogue is None:
            followup = self.library.lookup(query.model_copy(update={
                "topic": draft.search_topics[0], "related_topics": draft.search_topics[1:],
            }))
            if followup.status == "unavailable":
                return Issue(code="unavailable", reason="Follow-up teaching research is unavailable.", retryable=True)
            improved = {
                material.source.source_id: material for material in followup.materials
                if (material.coverage_summary or material.permitted_excerpt) and (
                    material.source.source_id not in materials
                    or (material.material_kind == "web_page"
                        and materials[material.source.source_id].material_kind != "web_page")
                )
            }
            if improved:
                materials.update(improved)
                draft = self._draft(goal, direction, context, materials)
        if isinstance(draft, CoverageGap):
            return Issue(code="insufficient_coverage", reason=draft.coverage_gap)
        approved = {source_id: material.source for source_id, material in materials.items()}
        course_only = frozenset(source_id for source_id, material in materials.items() if material.coverage_level == "course")
        return resolve_route(draft, goal=goal, direction=direction, approved=approved, course_only=course_only), draft.rationale

    def _draft(self, goal: str, direction: str, context: dict, materials: dict[str, Material]) -> RouteDraft | CoverageGap:
        return PlanningDraft.validate_json(self.model.generate(
            BUILD_ROUTE,
            {
                "goal": goal, "direction": direction, **context,
                "materials": [
                    {"source_id": source_id, "title": material.source.title, "locator": material.source.locator,
                     "institution": material.source.institution, "source_priority": material.source_priority,
                     "material_kind": material.material_kind,
                     "coverage_level": material.coverage_level, "coverage_summary": material.coverage_summary,
                     "excerpt": material.permitted_excerpt}
                    for source_id, material in materials.items()
                ],
            },
            PlanningDraft.json_schema(),
        ))

    @staticmethod
    def _run(request: WorkerRequest, result_type: type[Result], operation: Callable[[], object]) -> Result:
        try:
            value = operation()
        except TimeoutError:
            value = Issue(code="unavailable", reason="Planning timed out. Retry the same request.", retryable=True)
        except ModelUnavailable as exc:
            value = Issue(code="unavailable", reason=str(exc), retryable=exc.retryable)
        except ValueError:
            value = Issue(code="invalid_output", reason="Planner could not validate the generated result.")
        fields = {"issue": value} if isinstance(value, Issue) else {"output": value}
        return result_type(
            request_id=request.request_id, action=request.action, references=request.references, **fields,
        )
