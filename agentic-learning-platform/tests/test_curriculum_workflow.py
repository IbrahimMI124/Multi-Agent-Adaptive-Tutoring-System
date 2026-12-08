from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest

from app.agents.planner.schemas import Clarification, PreviewResult
from app.db.database import OrchestratorDatabase
from app.db.repositories import CurriculumIssue, CurriculumRepository
from app.orchestrator.workflows import BuildSelection, CurriculumWorkflow, ReplanSelection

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


@pytest.mark.parametrize("invalid", ["cycle", "changed_goal", "empty_rationale"])
def test_replan_validation_preserves_the_active_route(tmp_path, invalid):
    class InvalidReplan(FixturePlanner):
        def replan_curriculum(self, request):
            report = super().replan_curriculum(request)
            proposal = report.output.proposal
            if invalid == "cycle":
                reverse = proposal.prerequisites[0].model_copy(update={
                    "upstream_course_id": ARCHITECTURE.id, "downstream_course_id": CONTRACTS.id,
                    "upstream_objective_ids": ("justify_choice",),
                })
                proposal = proposal.model_copy(update={"prerequisites": (*proposal.prerequisites, reverse)})
            elif invalid == "changed_goal":
                proposal = proposal.model_copy(update={"goal": "A goal without an approved preview"})
            output = report.output.model_copy(update={
                "proposal": proposal, "rationale": " " if invalid == "empty_rationale" else report.output.rationale,
            })
            return report.model_copy(update={"output": output})

    workflow = CurriculumWorkflow(CurriculumRepository(OrchestratorDatabase(tmp_path / "curriculum.db")), InvalidReplan())
    preview = workflow.preview_goal(LEARNER, "preview", PROPOSAL.goal)
    original = workflow.build_curriculum(LEARNER, "publish", BuildSelection(preview_id=preview.preview_id))
    selection = ReplanSelection(reason="Adjust the approach")
    with pytest.raises(CurriculumIssue) as rejected:
        workflow.replan_curriculum(LEARNER, "invalid", 1, selection)
    assert rejected.value.issue.code == "invalid_output"
    assert workflow.get_curriculum(LEARNER) == original
    with pytest.raises(CurriculumIssue, match="Curriculum is unavailable"):
        workflow.get_curriculum(LEARNER, 2)


def test_replan_reuses_frozen_request_and_only_one_replacement_wins(tmp_path):
    barrier = Barrier(2)
    calls = []

    class SlotPlanner(FixturePlanner):
        def replan_curriculum(self, request):
            calls.append(request)
            if len(calls) == 1:
                raise TimeoutError
            if request.payload.curriculum.version == 1:
                barrier.wait(timeout=5)
            return super().replan_curriculum(request)

    path = tmp_path / "curriculum.db"
    planner = SlotPlanner()
    workflow = CurriculumWorkflow(CurriculumRepository(OrchestratorDatabase(path)), planner)
    preview = workflow.preview_goal(LEARNER, "preview", PROPOSAL.goal)
    workflow.build_curriculum(LEARNER, "publish", BuildSelection(preview_id=preview.preview_id))
    updated = workflow.preview_goal(LEARNER, "updated", "A revised software architecture goal")
    selections = {
        "retry": ReplanSelection(reason="Change the goal", updated_preview_id=updated.preview_id),
        "other": ReplanSelection(reason="Reconsider the existing goal"),
    }
    with pytest.raises(CurriculumIssue) as timed_out:
        workflow.replan_curriculum(LEARNER, "retry", 1, selections["retry"])
    assert timed_out.value.issue.retryable and workflow.get_curriculum(LEARNER).curriculum.version == 1

    reopened = CurriculumWorkflow(CurriculumRepository(OrchestratorDatabase(path)), planner)

    def accept(request_id):
        try:
            return reopened.replan_curriculum(LEARNER, request_id, 1, selections[request_id])
        except CurriculumIssue as exc:
            return exc.issue

    with ThreadPoolExecutor(2) as pool:
        outcomes = dict(zip(selections, pool.map(accept, selections)))
    assert sum(getattr(result, "code", None) == "conflict" for result in outcomes.values()) == 1
    winner = next(key for key, outcome in outcomes.items() if hasattr(outcome, "curriculum"))
    approved = outcomes[winner]
    assert calls[0] == next(call for call in calls[1:] if call.request_id == "retry")
    assert approved.curriculum.version == 2 and reopened.get_curriculum(LEARNER) == approved
    assert approved.revision.previous_version == 1 and approved.revision.reason == selections[winner].reason
    assert approved.curriculum.proposal.goal == (updated.preview.goal if winner == "retry" else preview.preview.goal)

    assert accept(winner) == approved
    assert len(calls) == 3
    latest = reopened.replan_curriculum(LEARNER, "third", 2, ReplanSelection(reason="Revise the published plan again"))
    replay = accept(winner)
    assert latest.curriculum.version == 3 and reopened.get_curriculum(LEARNER) == latest
    assert replay.curriculum.version == 2 and not replay.active


def test_replan_cannot_use_another_learners_preview(tmp_path):
    workflow = CurriculumWorkflow(CurriculumRepository(OrchestratorDatabase(tmp_path / "curriculum.db")), FixturePlanner())
    own = workflow.preview_goal(LEARNER, "preview", PROPOSAL.goal)
    original = workflow.build_curriculum(LEARNER, "publish", BuildSelection(preview_id=own.preview_id))
    foreign = workflow.preview_goal(OTHER, "preview", "Another learner's goal")
    with pytest.raises(CurriculumIssue, match="Goal preview is unavailable"):
        workflow.replan_curriculum(LEARNER, "new", 1, ReplanSelection(reason="New goal", updated_preview_id=foreign.preview_id))
    with pytest.raises(CurriculumIssue, match="Curriculum is unavailable"):
        workflow.replan_curriculum(OTHER, "new", 1, ReplanSelection(reason="Try a foreign plan"))
    assert workflow.get_curriculum(LEARNER) == original
