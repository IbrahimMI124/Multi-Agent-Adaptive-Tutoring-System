"""Load only the fixtures the selected component tests actually request."""

import pytest


@pytest.fixture
def planner():
    from .fakes.planner import FixturePlanner

    return FixturePlanner()


@pytest.fixture
def tutor():
    from .fakes.tutor import FixtureTutor

    return FixtureTutor()


@pytest.fixture
def assessment():
    from .fakes.assessment import FixtureAssessment

    return FixtureAssessment()


@pytest.fixture
def library():
    from .fakes.library import FixtureLibrary

    return FixtureLibrary()


@pytest.fixture
def context_record():
    from app.agents.learning_context.schemas import ContextRecord

    from .component_fixtures import CONTRACTS

    return ContextRecord(session_id="session-1", curriculum_version=1, course_id=CONTRACTS.id)


@pytest.fixture
def tutor_assignment():
    from app.contracts.models import StudyRecommendation

    from .component_fixtures import CONTRACTS

    return (StudyRecommendation(
        course_id=CONTRACTS.id, objective_ids=("spec_parts",), action="study", reason="Fixture assignment",
    ),)


@pytest.fixture
def teaching_strategy():
    from app.agents.tutor.schemas import Strategy

    return Strategy(id="guided-practice", version=1, instructions="Ask a question and offer a hint.")


@pytest.fixture
def teaching_session(context_record, tutor_assignment, teaching_strategy):
    from app.orchestrator.orchestrator import TeachingSession

    from .component_fixtures import CONTRACTS

    return TeachingSession(
        context=context_record, objective=CONTRACTS.objectives[0], assignment=tutor_assignment,
        assignment_revision=1, strategy=teaching_strategy,
    )


@pytest.fixture
def turn_store(teaching_session):
    from .fakes.turn_store import MemoryTurnStore

    return MemoryTurnStore("learner-1", teaching_session)
