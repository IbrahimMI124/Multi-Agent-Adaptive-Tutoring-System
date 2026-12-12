"""Optional standalone authenticated learner API with a model-backed Assessment.

Run with uvicorn app.assessment_runtime:create_app --factory. Existing workbench
entry points remain unchanged. The approved-material file is maintained outside
version control and supplied by the operator.
"""
import json
import math
import os
from pathlib import Path
from urllib.parse import urlsplit

from .agents.assessment.model import ChatCompletionsModel
from .agents.assessment.worker import GroundedAssessment
from .agents.planner.workbench import WorkbenchPlanner
from .agents.tutor.workbench import WorkbenchTutor
from .api.learner_app import create_learner_app
from .db.database import OrchestratorDatabase
from .services.knowledge_service import Material, MaterialResult


class ApprovedMaterials:
    """An exact objective-to-approved-excerpt mapping; no live web retrieval."""
    def __init__(self, path):
        content = json.loads(Path(path).read_text())
        if not isinstance(content, dict):
            raise ValueError('Assessment material must be an object keyed by objective statement')
        self.materials = {key: tuple(Material.model_validate(m) for m in entries) for key, entries in content.items()}
        if any(not isinstance(key, str) or not key.strip() or not entries for key, entries in self.materials.items()):
            raise ValueError('Each objective must have approved material')
        for entries in self.materials.values():
            seen = set()
            for material in entries:
                source = material.source
                url = urlsplit(source.url)
                if (not source.source_id.strip() or not source.title.strip() or not source.institution.strip()
                    or url.scheme != 'https' or not url.hostname or url.username or url.password
                    or not material.permitted_excerpt or not material.permitted_excerpt.strip()):
                    raise ValueError('Approved material requires complete provenance and a permitted excerpt')
                if source.source_id in seen:
                    raise ValueError('Duplicate source ID for an objective')
                seen.add(source.source_id)

    def lookup(self, query):
        matches = tuple(m for m in self.materials.get(query.topic, ()) if m.source.source_id in query.source_ids)
        return MaterialResult(status='found' if matches else 'insufficient_coverage', materials=matches)


def create_app():
    timeout = float(os.getenv('ASSESSMENT_TIMEOUT_SECONDS', '150'))
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('ASSESSMENT_TIMEOUT_SECONDS must be finite and positive')
    model = ChatCompletionsModel(os.environ['ASSESSMENT_BASE_URL'], os.environ['ASSESSMENT_MODEL'], os.environ['ASSESSMENT_API_KEY'], timeout)
    library = ApprovedMaterials(os.environ['ASSESSMENT_MATERIALS'])
    database = OrchestratorDatabase(Path(os.environ['LEARNER_DB']))
    accounts = json.loads(Path(os.environ['LEARNER_ACCOUNTS']).read_text())
    return create_learner_app(database, accounts, WorkbenchPlanner(), WorkbenchTutor(), GroundedAssessment(model, library), worker_lease_seconds=timeout + 10)
