"""Read boundary for the shared teaching library."""

from typing import Literal, Protocol

from ..contracts.common import Contract
from ..contracts.models import Depth, SourceReference


class MaterialQuery(Contract):
    subject_tags: tuple[str, ...]
    topic: str
    depth: Depth
    source_ids: tuple[str, ...] = ()


class Material(Contract):
    source: SourceReference
    permitted_excerpt: str | None = None
    version_fingerprint: str | None = None
    coverage_summary: str | None = None
    coverage_level: Literal["course", "topic"] = "topic"


class MaterialResult(Contract):
    status: Literal["found", "insufficient_coverage", "unavailable"]
    materials: tuple[Material, ...] = ()


class TeachingLibrary(Protocol):
    def lookup(self, query: MaterialQuery) -> MaterialResult: ...
