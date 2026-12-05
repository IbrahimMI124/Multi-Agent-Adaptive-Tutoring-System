from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest

from app.agents.planner.schemas import Clarification, PreviewResult
from app.db.database import OrchestratorDatabase
from app.db.repositories import CurriculumIssue, CurriculumRepository
from app.orchestrator.workflows import BuildSelection, CurriculumWorkflow

from .component_fixtures import ARCHITECTURE, CONTRACTS, PROPOSAL
from .fakes.planner import FixturePlanner

LEARNER = "learner-a"
OTHER = "learner-b"


class RecordingPlanner(FixturePlanner):
    def __init__(self):
        self.previews = []
        self.builds = []

    def preview_goal(self, request):
        self.previews.append(request)
        return super().preview_goal(request)

    def build_curriculum(self, request):
        self.builds.append(request)
        return super().build_curriculum(request)


def test_publish_owned_route_and_replay_after_repository_restart(tmp_path):
    path = tmp_path / "workflow.sqlite3"
    planner = RecordingPlanner()
    workflow = CurriculumWorkflow(CurriculumRepository(OrchestratorDatabase(path)), planner)
    preview = workflow.preview_goal(LEARNER, "preview", PROPOSAL.goal)
    selection = BuildSelection(preview_id=preview.preview_id)
    with pytest.raises(CurriculumIssue, match="Goal preview is unavailable"):
        workflow.build_curriculum(OTHER, "build", selection)

    roadmap = workflow.build_curriculum(LEARNER, "build", selection)
    assert roadmap.curriculum.version == 1
    open_course, locked_course = roadmap.courses
    assert (open_course.course.id, open_course.available) == (CONTRACTS.id, True)
    assert (locked_course.course.id, locked_course.available, locked_course.blocked_by) == (
        ARCHITECTURE.id, False, (CONTRACTS.id,),
    )
    assert locked_course.course.objectives == ARCHITECTURE.objectives
    assert planner.builds[0].payload.selected_direction == preview.preview.interpreted_direction

    reopened = CurriculumWorkflow(CurriculumRepository(OrchestratorDatabase(path)), planner)
    assert reopened.preview_goal(LEARNER, "preview", PROPOSAL.goal) == preview
    assert reopened.build_curriculum(LEARNER, "build", selection) == roadmap
    assert reopened.get_curriculum(LEARNER, 1) == roadmap
    assert (len(planner.previews), len(planner.builds)) == (1, 1)
    with pytest.raises(CurriculumIssue, match="different input"):
        reopened.preview_goal(LEARNER, "preview", "Different goal")
    with pytest.raises(CurriculumIssue, match="Use replan"):
        reopened.build_curriculum(LEARNER, "second-build", selection)
    with pytest.raises(CurriculumIssue, match="Curriculum is unavailable"):
        reopened.get_curriculum(OTHER, 1)


def test_timeout_reuses_preview_id_and_clarification_cannot_be_published(tmp_path):
    class ClarifyingPlanner(RecordingPlanner):
        def preview_goal(self, request):
            self.previews.append(request)
            if len(self.previews) == 1:
                raise TimeoutError
            if request.payload.clarifications:
                return FixturePlanner.preview_goal(self, request)
            return PreviewResult(
                request_id=request.request_id, action=request.action, references=request.references,
                output=Clarification(question="Which area should we focus on?"),
            )

    planner = ClarifyingPlanner()
    workflow = CurriculumWorkflow(CurriculumRepository(OrchestratorDatabase(tmp_path / "state.db")), planner)
    with pytest.raises(CurriculumIssue, match="timed out") as timeout:
        workflow.preview_goal(LEARNER, "p1", PROPOSAL.goal)
    assert timeout.value.issue.retryable
    assert isinstance(workflow.preview_goal(LEARNER, "p1", PROPOSAL.goal), Clarification)
    assert planner.previews[0] == planner.previews[1]
    assert workflow.preview_goal(LEARNER, "p1", PROPOSAL.goal).question.startswith("Which area")
    assert len(planner.previews) == 2
    with pytest.raises(CurriculumIssue, match="Goal preview is unavailable"):
        workflow.build_curriculum(LEARNER, "build", BuildSelection(preview_id=planner.previews[0].references.preview_id))

    clarified = workflow.preview_goal(LEARNER, "p2", PROPOSAL.goal, ("Interface contracts",))
    assert clarified.preview_id != planner.previews[0].references.preview_id
    assert planner.previews[-1].payload.clarifications == ("Interface contracts",)
    with pytest.raises(CurriculumIssue, match="direction"):
        workflow.build_curriculum(LEARNER, "build", BuildSelection(
            preview_id=clarified.preview_id, selected_direction="Unlisted direction",
        ))


def test_invalid_curriculum_result_is_rejected_before_publication(tmp_path):
    class InvalidPlanner(FixturePlanner):
        def build_curriculum(self, request):
            report = super().build_curriculum(request)
            reversed_edge = PROPOSAL.prerequisites[0].model_copy(update={
                "upstream_course_id": ARCHITECTURE.id, "downstream_course_id": CONTRACTS.id,
                "upstream_objective_ids": ("justify_choice",),
            })
            invalid = report.output.model_copy(update={"prerequisites": (*PROPOSAL.prerequisites, reversed_edge)})
            return report.model_copy(update={"output": invalid})

    workflow = CurriculumWorkflow(CurriculumRepository(OrchestratorDatabase(tmp_path / "state.db")), InvalidPlanner())
    preview = workflow.preview_goal(LEARNER, "preview", PROPOSAL.goal)
    with pytest.raises(CurriculumIssue) as invalid:
        workflow.build_curriculum(LEARNER, "build", BuildSelection(preview_id=preview.preview_id))
    assert invalid.value.issue.code == "invalid_output"
    with pytest.raises(CurriculumIssue, match="Curriculum is unavailable"):
        workflow.get_curriculum(LEARNER, 1)


def test_concurrent_publications_activate_only_one_route(tmp_path):
    class ConcurrentPlanner(FixturePlanner):
        def build_curriculum(self, request):
            proposals_ready.wait(timeout=5)
            return super().build_curriculum(request)

    proposals_ready = Barrier(2)
    workflow = CurriculumWorkflow(CurriculumRepository(OrchestratorDatabase(tmp_path / "state.db")), ConcurrentPlanner())
    previews = [
        workflow.preview_goal(LEARNER, f"preview-{number}", f"Goal {number}") for number in (1, 2)
    ]

    def publish(preview):
        try:
            return workflow.build_curriculum(LEARNER, preview.preview_id, BuildSelection(preview_id=preview.preview_id))
        except CurriculumIssue as exc:
            return exc.issue

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = tuple(pool.map(publish, previews))
    assert sum(hasattr(result, "curriculum") for result in outcomes) == 1
    assert sum(getattr(result, "code", None) == "conflict" for result in outcomes) == 1
    accepted = next(result for result in outcomes if hasattr(result, "curriculum"))
    assert workflow.get_curriculum(LEARNER, 1) == accepted
    assert publish(next(p for p in previews if p.preview.goal == accepted.curriculum.proposal.goal)) == accepted


def test_expired_worker_cannot_publish_over_reclaimed_preview_operation(tmp_path):
    started, release = Event(), Event()
    now = [10.0]

    class SlowPlanner(RecordingPlanner):
        def preview_goal(self, request):
            result = super().preview_goal(request)
            if len(self.previews) == 1:
                started.set()
                assert release.wait(timeout=5)
                return result.model_copy(update={"output": result.output.model_copy(update={
                    "interpreted_direction": "An older result that must not be published",
                })})
            return result

    planner = SlowPlanner()
    workflow = CurriculumWorkflow(
        CurriculumRepository(OrchestratorDatabase(tmp_path / "state.db"), lease_seconds=4, clock=lambda: now[0]),
        planner,
    )
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(workflow.preview_goal, LEARNER, "one", PROPOSAL.goal)
        try:
            assert started.wait(timeout=5)
            with pytest.raises(CurriculumIssue, match="in progress") as pending:
                workflow.preview_goal(LEARNER, "one", PROPOSAL.goal)
            assert pending.value.issue.retryable
            now[0] += 5
            accepted = workflow.preview_goal(LEARNER, "one", PROPOSAL.goal)
            assert accepted.preview.interpreted_direction == PROPOSAL.direction
        finally:
            release.set()
        assert first.result(timeout=5) == accepted
    assert len(planner.previews) == 2
    assert planner.previews[0] == planner.previews[1]
