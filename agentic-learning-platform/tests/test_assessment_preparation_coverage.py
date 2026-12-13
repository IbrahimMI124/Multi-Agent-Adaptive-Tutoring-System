"""Regression cases from the grounded preparation and verification run."""

import pytest

from app.agents.assessment.worker import GroundedAssessment
from app.services.knowledge_service import Material, MaterialResult
from app.orchestrator.assessment_state import valid_preparation

from .test_grounded_assessment import Library, Model, requests


def with_items(prepared, *items):
    return prepared.model_copy(update={
        "snapshot": prepared.snapshot.model_copy(update={"items": items}),
        "presentation": prepared.presentation.model_copy(update={"items": tuple(i.presentation for i in items)}),
    })


@pytest.mark.parametrize("reasoning", ["required", "optional", "absent"])
def test_objective_reasoning_coverage_accepts_required_factual_criteria(reasoning):
    request, prepared = requests()
    first, second = prepared.snapshot.items
    criterion, = second.criteria
    factual = criterion.model_copy(update={"id": f"{criterion.id}:fact", "reasoning_required": False})
    criteria = (factual,) if reasoning == "absent" else (
        factual, criterion.model_copy(update={"required": reasoning == "required"}),
    )
    candidate = with_items(prepared, first, second.model_copy(update={"criteria": criteria}))
    result = GroundedAssessment(Model(candidate), Library()).prepare_assessment(request)
    if reasoning == "required":
        assert result.output is not None, result.issue
        assert valid_preparation(request, result.output)
    else:
        assert result.issue is not None and result.issue.code == "invalid_output" and result.issue.retryable
        assert not valid_preparation(request, candidate)


@pytest.mark.parametrize("grounding", ["complete", "missing_reference", "missing_excerpt", "uncited_excerpt", "unrelated_source"])
def test_shared_item_checks_sources_for_each_objective(grounding):
    request, prepared = requests()
    first, second = prepared.snapshot.items
    first_source, = first.source_references
    second_source = first_source.model_copy(update={"source_id": "second-approved"})
    extra_source = first_source.model_copy(update={"source_id": "extra-approved"})
    outside_source = first_source.model_copy(update={"source_id": "outside-scope"})
    first_objective, second_objective = request.payload.syllabus.objectives
    syllabus = request.payload.syllabus.model_copy(update={"objectives": (
        first_objective,
        second_objective.model_copy(update={"sources": (second_source, extra_source)}),
    )})
    request = request.model_copy(update={"payload": request.payload.model_copy(update={"syllabus": syllabus})})
    first_material = Material(source=first_source, permitted_excerpt="Approved excerpt about caller obligations.")
    second_material = Material(source=second_source, permitted_excerpt="Approved excerpt about observable behavior.")
    extra_material = Material(source=extra_source, permitted_excerpt="An excerpt from an uncited source.")

    class ObjectiveLibrary:
        def lookup(self, query):
            materials = (first_material,) if query.topic == first_objective.statement else (second_material, extra_material)
            return MaterialResult(status="found", materials=materials)

    sources = (first_source, second_source)
    excerpts = (first_material.permitted_excerpt, second_material.permitted_excerpt)
    if grounding == "missing_reference":
        sources, excerpts = sources[:1], excerpts[:1]
    elif grounding == "missing_excerpt":
        excerpts = excerpts[:1]
    elif grounding == "uncited_excerpt":
        excerpts = (excerpts[0], extra_material.permitted_excerpt)
    elif grounding == "unrelated_source":
        sources = (*sources, outside_source)
    shared = first.model_copy(update={
        "criteria": (*first.criteria, *second.criteria), "source_references": sources,
        "permitted_excerpts": excerpts,
    })
    candidate = with_items(prepared, shared)
    result = GroundedAssessment(Model(candidate), ObjectiveLibrary()).prepare_assessment(request)
    if grounding == "complete":
        assert result.output is not None, result.issue
        assert valid_preparation(request, result.output)
    else:
        assert result.issue is not None and result.issue.code == "invalid_output" and result.issue.retryable
