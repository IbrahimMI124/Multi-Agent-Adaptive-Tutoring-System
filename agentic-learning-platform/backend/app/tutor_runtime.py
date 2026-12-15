"""Optional authenticated learner API with the grounded Tutor worker."""

import math
import os
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import TypeAdapter

from .agents.assessment.workbench import WorkbenchAssessment
from .agents.planner.catalogue import MATERIALS
from .agents.planner.workbench import WorkbenchPlanner
from .agents.tutor.worker import GroundedTutor
from .api.learner_app import create_learner_app
from .db.database import OrchestratorDatabase
from .services.knowledge_service import Material, MaterialQuery, MaterialResult
from .services.llm_service import ChatCompletionsModel
from .services.web_teaching_library import SEARCH_BUDGET, WebTeachingLibrary


class ApprovedTutorMaterials:
    """Read local material supplied by the Teaching Library maintainer."""

    def __init__(self, path: Path | None = None, web: WebTeachingLibrary | None = None):
        self.web = web
        self.materials = TypeAdapter(dict[str, tuple[Material, ...]]).validate_json(path.read_bytes()) if path else {}
        for objective, entries in self.materials.items():
            if not objective.strip() or not entries:
                raise ValueError("Each Tutor objective in the material file needs an approved excerpt")
            if len({entry.source.source_id for entry in entries}) != len(entries):
                raise ValueError("Use one material record per source ID and objective")
            for entry in entries:
                source = entry.source
                url = urlsplit(source.url)
                if (
                    not all((source.source_id.strip(), source.title.strip(), source.institution.strip(),
                             (entry.permitted_excerpt or "").strip()))
                    or url.scheme not in ("https", "http") or not url.hostname or url.username or url.password
                ):
                    raise ValueError("Tutor material requires valid source metadata and a permitted excerpt")

    def lookup(self, query: MaterialQuery) -> MaterialResult:
        matches = tuple(
            material for material in self.materials.get(query.topic, ())
            if material.source.source_id in query.source_ids
        )
        matches += tuple(
            material for material in MATERIALS
            if material.source.source_id in query.source_ids and material.coverage_level == "topic"
        )
        if self.web is not None and any(ref.source_id.startswith("web-") for ref in query.source_references):
            remaining = set(query.source_ids) - {material.source.source_id for material in matches}
            if remaining:
                discovered = self.web.lookup(query.model_copy(update={
                    "source_ids": tuple(source_id for source_id in query.source_ids if source_id in remaining),
                    "source_references": tuple(ref for ref in query.source_references if ref.source_id in remaining),
                }))
                if not matches:
                    return discovered
                matches += discovered.materials
        return MaterialResult(status="found" if matches else "insufficient_coverage", materials=matches)


def configured_tutor() -> tuple[GroundedTutor, float]:
    timeout = float(os.environ.get("TUTOR_TIMEOUT_SECONDS", "150"))
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("TUTOR_TIMEOUT_SECONDS must be finite and positive")
    materials_path = os.getenv("TUTOR_MATERIALS")
    search_url = os.getenv("TEACHING_SEARCH_URL")
    library = ApprovedTutorMaterials(
        Path(materials_path) if materials_path else None,
        web=WebTeachingLibrary(search_url) if search_url else None,
    )
    model = ChatCompletionsModel(
        os.environ["TUTOR_BASE_URL"], os.environ["TUTOR_MODEL"], os.environ["TUTOR_API_KEY"],
        timeout=timeout, reasoning_effort=os.environ.get("TUTOR_REASONING_EFFORT"),
    )
    return GroundedTutor(model, library), timeout


def create_app():
    tutor, timeout = configured_tutor()
    accounts = TypeAdapter(dict[str, str]).validate_json(Path(os.environ["LEARNER_ACCOUNTS"]).read_bytes())
    database = OrchestratorDatabase(Path(os.environ["LEARNER_DB"]))
    return create_learner_app(
        database, accounts, WorkbenchPlanner(), tutor, WorkbenchAssessment(),
        worker_lease_seconds=timeout + (SEARCH_BUDGET if os.getenv("TEACHING_SEARCH_URL") else 0) + 10,
    )
