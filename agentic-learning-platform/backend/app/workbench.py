"""Start the learner API with local seed accounts and deterministic workers."""

import json
import os
from pathlib import Path

from .agents.assessment.workbench import WorkbenchAssessment
from .agents.planner.workbench import WorkbenchPlanner
from .agents.tutor.workbench import WorkbenchTutor
from .api.learner_app import create_learner_app
from .db.database import OrchestratorDatabase


def create_app():
    database = OrchestratorDatabase(Path(os.environ["LEARNER_DB"]))
    accounts = json.loads(Path(os.environ["LEARNER_ACCOUNTS"]).read_text())
    return create_learner_app(database, accounts, WorkbenchPlanner(), WorkbenchTutor(), WorkbenchAssessment())
