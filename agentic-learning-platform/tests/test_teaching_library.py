from app.services.knowledge_service import MaterialQuery

from .component_fixtures import SPEC_SOURCE


def test_library_returns_approved_provenance_or_an_explicit_gap(library):
    query = MaterialQuery(subject_tags=("software-engineering",), topic="specifications",
                          depth="explain", source_ids=(SPEC_SOURCE.source_id,))
    result = library.lookup(query)
    assert result.status == "found"
    assert result.materials[0].source == SPEC_SOURCE
    assert library.lookup(query.model_copy(update={"depth": "analyze"})).status == "insufficient_coverage"
    assert library.lookup(query.model_copy(update={"source_ids": ("unapproved",)})).materials == ()
