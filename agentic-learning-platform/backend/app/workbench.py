"""Start one learner API with independently configurable workers."""

import json
import os
from pathlib import Path

from .agents.assessment.agent import AssessmentEngine
from .agents.assessment.workbench import WorkbenchAssessment
from .agents.planner.agent import Planner
from .agents.planner.workbench import WorkbenchPlanner
from .agents.planner.worker import GroundedPlanner, RESEARCH_PASSES
from .agents.tutor.agent import Tutor
from .agents.tutor.workbench import WorkbenchTutor
from .api.learner_app import create_learner_app
from .assessment_runtime import configured_assessment
from .db.database import OrchestratorDatabase
from .services.llm_service import ChatCompletionsModel
from .services.web_teaching_library import SEARCH_BUDGET, WebTeachingLibrary
from .tutor_runtime import configured_tutor


def configured_planner(base_url: str) -> tuple[GroundedPlanner, float]:
    timeout = float(os.getenv("PLANNER_TIMEOUT_SECONDS", "150"))
    if not 0 < timeout < float("inf"):
        raise ValueError("PLANNER_TIMEOUT_SECONDS must be positive and finite")
    model = ChatCompletionsModel(
        base_url, os.environ["PLANNER_MODEL"], os.environ["PLANNER_API_KEY"], timeout=timeout,
        reasoning_effort=os.getenv("PLANNER_REASONING_EFFORT"),
    )
    search_url = os.getenv("TEACHING_SEARCH_URL")
    library = WebTeachingLibrary(search_url) if search_url else None
    return GroundedPlanner(model, library), timeout


def create_app():
    database = OrchestratorDatabase(Path(os.environ["LEARNER_DB"]))
    accounts = json.loads(Path(os.environ["LEARNER_ACCOUNTS"]).read_text())
    planner: Planner = WorkbenchPlanner()
    tutor: Tutor = WorkbenchTutor()
    assessment: AssessmentEngine = WorkbenchAssessment()
    planner_lease = None
    worker_lease = 30.0
    search_budget = SEARCH_BUDGET if os.getenv("TEACHING_SEARCH_URL") else 0
    if base_url := os.getenv("PLANNER_BASE_URL"):
        planner, timeout = configured_planner(base_url)
        planner_lease = RESEARCH_PASSES * (timeout + search_budget) + 10 if search_budget else timeout + 10
    if os.getenv("TUTOR_BASE_URL"):
        tutor, timeout = configured_tutor()
        worker_lease = max(worker_lease, timeout + search_budget + 10)
    if os.getenv("ASSESSMENT_BASE_URL"):
        assessment, timeout = configured_assessment()
        worker_lease = max(worker_lease, timeout + 10)
    return create_learner_app(
        database, accounts, planner, tutor, assessment,
        planner_lease_seconds=planner_lease, worker_lease_seconds=worker_lease,
        workspace_status={
            "planner": "model" if os.getenv("PLANNER_BASE_URL") else "fixture",
            "tutor": "model" if os.getenv("TUTOR_BASE_URL") else "fixture",
            "assessment": "model" if os.getenv("ASSESSMENT_BASE_URL") else "fixture",
            "web": "configured" if os.getenv("TEACHING_SEARCH_URL") else "unconfigured",
        },
    )
