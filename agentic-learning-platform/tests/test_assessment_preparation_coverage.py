"""Regression cases from the grounded preparation and verification run."""

import pytest

from app.agents.assessment.worker import GroundedAssessment
from app.agents.assessment.schemas import Answer, Exclusions, GradeInput, GradeRequest, prompt_fingerprint
from app.services.knowledge_service import Material, MaterialResult
from app.orchestrator.assessment_state import Attempt, valid_grade, valid_preparation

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


def test_legacy_explanatory_depth_still_requires_reasoning():
    request, prepared = requests()
    first, second = prepared.snapshot.items
    first_objective, second_objective = request.payload.syllabus.objectives
    legacy = second_objective.model_copy(update={
        "demonstration": second_objective.demonstration.model_copy(update={"reasoning_required": False}),
    })
    course = request.payload.syllabus.model_copy(update={"objectives": (first_objective, legacy)})
    request = request.model_copy(update={"payload": request.payload.model_copy(update={"syllabus": course})})
    (criterion,) = second.criteria
    candidate = with_items(prepared, first, second.model_copy(update={
        "criteria": (criterion.model_copy(update={"reasoning_required": False}),),
    }))
    result = GroundedAssessment(Model(candidate), Library()).prepare_assessment(request)
    assert result.issue is not None and result.issue.affected_refs == ("abstraction",)
    assert not valid_preparation(request, candidate)
    assert valid_preparation(request, prepared)


def test_deterministic_criterion_cannot_award_reasoning_credit():
    request, prepared = requests()
    first, second = prepared.snapshot.items
    criterion = first.criteria[0].model_copy(update={
        "method": "deterministic", "scoring_rules": ("accepted: correct result",),
    })
    legacy = with_items(prepared, first.model_copy(update={"criteria": (criterion,)}), second)
    model = Model(legacy)
    worker = GroundedAssessment(model, Library())
    preparation = worker.prepare_assessment(request)
    assert preparation.issue is not None and preparation.issue.retryable
    assert not valid_preparation(request, legacy)

    answers = (
        Answer(item_id=first.presentation.id, text="correct result", working="I guessed."),
        Answer(item_id=second.presentation.id, text="The guarantee stays because the contract specifies the observable result."),
    )
    grade = worker.grade_submission(GradeRequest(
        request_id="grade", action="grade_submission", references=request.references,
        payload=GradeInput(snapshot=legacy.snapshot, answers=answers),
    )).output
    saved = Attempt(
        id="attempt", session_id="session", curriculum_version=1, course_id=request.references.course_id,
        scope=legacy.snapshot.scope, status="grading", prepared=legacy, answers=answers,
    )
    assert grade is not None and grade.outcome == "not_passed" and valid_grade(saved, grade)
    assert grade.objective_evidence[0].status == "partial"
    forged = grade.model_copy(update={
        "outcome": "passed",
        "judgments": tuple(j.model_copy(update={"outcome": "met"}) for j in grade.judgments),
        "objective_evidence": tuple(e.model_copy(update={"status": "demonstrated"}) for e in grade.objective_evidence),
    })
    assert not valid_grade(saved, forged)


def test_required_reasoning_is_visible_in_presentation_and_snapshot():
    request, prepared = requests()
    first, second = prepared.snapshot.items
    public = second.presentation.model_copy(update={
        "reasoning_required": False, "instructions": "State the documented result.",
    })
    hidden = with_items(prepared, first, second.model_copy(update={"presentation": public}))
    assert not valid_preparation(request, hidden)

    result = GroundedAssessment(Model(hidden), Library()).prepare_assessment(request)
    assert result.output is not None and valid_preparation(request, result.output)
    item = result.output.presentation.items[1]
    assert item.reasoning_required and item.instructions == "State the documented result.\nExplain your reasoning."
    assert result.output.snapshot.items[1].presentation == item


def test_blank_assessment_instructions_return_retryable_issue():
    request, prepared = requests()
    draft = prepared.model_copy(update={
        "presentation": prepared.presentation.model_copy(update={"instructions": " "}),
    })
    result = GroundedAssessment(Model(draft), Library()).prepare_assessment(request)
    assert result.output is None and result.issue.code == "invalid_output" and result.issue.retryable


@pytest.mark.parametrize("has_scoped_history", [False, True])
def test_orchestrator_honors_scoped_and_legacy_frozen_exclusions(has_scoped_history):
    request, prepared = requests()
    previous = prepared.snapshot.items[1].presentation.prompt
    history = Exclusions(
        prior_prompts=(previous,), prompt_fingerprints=(prompt_fingerprint(previous),),
        prior_prompts_by_objective={"spec_parts": (previous,)} if has_scoped_history else None,
    )
    request = request.model_copy(update={"payload": request.payload.model_copy(update={"exclusions": history})})
    assert valid_preparation(request, prepared) == has_scoped_history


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
