from app.services.knowledge_service import Material, MaterialResult

from ..component_fixtures import SPEC_SOURCE


class FixtureLibrary:
    """An approved reference fixture only, with no copied source excerpts."""

    def lookup(self, query):
        if (
            query.topic == "specifications"
            and query.depth in ("recall", "explain")
            and (not query.source_ids or SPEC_SOURCE.source_id in query.source_ids)
        ):
            return MaterialResult(status="found", materials=(Material(source=SPEC_SOURCE),))
        return MaterialResult(status="insufficient_coverage")
