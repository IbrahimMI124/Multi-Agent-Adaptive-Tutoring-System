"""Read boundary for the shared teaching library."""

from typing import Literal, Protocol

from ..contracts.common import Contract
from ..contracts.models import Depth, SourceReference


class MaterialQuery(Contract):
    subject_tags: tuple[str, ...]
    topic: str
    depth: Depth
    related_topics: tuple[str, ...] = ()
    source_ids: tuple[str, ...] = ()
    source_references: tuple[SourceReference, ...] = ()


class Material(Contract):
    source: SourceReference
    permitted_excerpt: str | None = None
    version_fingerprint: str | None = None
    coverage_summary: str | None = None
    coverage_level: Literal["course", "topic"] = "topic"
    source_priority: Literal[1, 2] = 1
    material_kind: Literal["catalogue", "web_snippet", "web_page"] = "catalogue"


class MaterialResult(Contract):
    status: Literal["found", "insufficient_coverage", "unavailable"]
    materials: tuple[Material, ...] = ()


class TeachingLibrary(Protocol):
    def lookup(self, query: MaterialQuery) -> MaterialResult: ...
