"""Start the learner API with local seed accounts and selectable planning."""

import json
import os
from pathlib import Path

from .agents.assessment.workbench import WorkbenchAssessment
from .agents.planner.catalogue import ARCHITECTURE_CATALOGUE, ArchitectureCatalogue
from .agents.planner.workbench import WorkbenchPlanner
from .agents.planner.worker import GroundedPlanner
from .agents.tutor.workbench import WorkbenchTutor
from .api.learner_app import create_learner_app
from .db.database import OrchestratorDatabase
from .services.llm_service import ChatCompletionsModel


def create_app():
    database = OrchestratorDatabase(Path(os.environ["LEARNER_DB"]))
    accounts = json.loads(Path(os.environ["LEARNER_ACCOUNTS"]).read_text())
    base_url = os.getenv("PLANNER_BASE_URL")
    if not base_url:
        return create_learner_app(database, accounts, WorkbenchPlanner(), WorkbenchTutor(), WorkbenchAssessment())

    timeout = float(os.getenv("PLANNER_TIMEOUT_SECONDS", "150"))
    if not 0 < timeout < float("inf"):
        raise ValueError("PLANNER_TIMEOUT_SECONDS must be positive and finite")
    model = ChatCompletionsModel(
        base_url, os.environ["PLANNER_MODEL"], os.environ["PLANNER_API_KEY"], timeout=timeout,
        reasoning_effort=os.getenv("PLANNER_REASONING_EFFORT"),
    )
    planner = GroundedPlanner(model, ArchitectureCatalogue(), ARCHITECTURE_CATALOGUE)
    return create_learner_app(
        database, accounts, planner, WorkbenchTutor(), WorkbenchAssessment(), planner_lease_seconds=timeout + 10,
    )
