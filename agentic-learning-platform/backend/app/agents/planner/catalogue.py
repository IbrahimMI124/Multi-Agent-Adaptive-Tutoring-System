"""Initial approved material for software architecture planning."""

from ...contracts.models import SourceReference
from ...services.knowledge_service import Material, MaterialQuery, MaterialResult

ARCHITECTURE_CATALOGUE = MaterialQuery(
    subject_tags=("software architecture",), topic="software interfaces and architectural trade-offs", depth="analyze",
)

MATERIALS = (
    Material(source=SourceReference(
        source_id="mit-specification-structure",
        title="Specifications",
        institution="MIT OpenCourseWare",
        url="https://ocw.mit.edu/ans7870/6/6.005/s16/classes/06-specifications/specs/",
        locator="Specification structure",
    ), coverage_summary=(
        "Distinguish caller preconditions from implementation postconditions and explain "
        "the guarantee for a call that satisfies the precondition."
    )),
    Material(source=SourceReference(
        source_id="mit-designing-specs",
        title="Designing Specifications",
        institution="MIT OpenCourseWare",
        url="https://ocw.mit.edu/ans7870/6/6.005/s16/classes/07-designing-specs/",
        locator="Declarative vs. operational specs; stronger vs. weaker specs",
    ), coverage_summary=(
        "Write a contract in terms of observable outcomes. Compare contract strength and "
        "reason about which implementations satisfy the specification."
    )),
    Material(source=SourceReference(
        source_id="mit-abstract-data-types",
        title="Abstract Data Types",
        institution="MIT OpenCourseWare",
        url="https://ocw.mit.edu/ans7870/6/6.005/s16/classes/12-abstract-data-types/",
        locator="What Abstraction Means; Representation Independence",
    ), coverage_summary=(
        "Separate the operations and guarantees of an abstract type from its representation. "
        "Use representation independence to reason about changing an implementation."
    )),
    Material(source=SourceReference(
        source_id="cmu-architecture",
        title="Architectures for Software Systems",
        institution="Carnegie Mellon University",
        url="https://mse.s3d.cmu.edu/0_documents/syllabi/sp2024/17633-sp2024-software-architecures-mseprof.pdf",
        locator="Course Description and Prior Knowledge",
    ), coverage_level="course", coverage_summary=(
        "Course-level coverage for architecture drivers, generating design alternatives, evaluating quality "
        "trade-offs, and documenting the rationale. Use a topic-level source for the analysis method."
    )),
    Material(source=SourceReference(
        source_id="cmu-sei-architecture-tradeoffs",
        title="Steps in an Architecture Tradeoff Analysis Method",
        institution="Carnegie Mellon University Software Engineering Institute",
        url="https://www.sei.cmu.edu/library/steps-in-an-architecture-tradeoff-analysis-method-quality-attribute-models-and-analysis/",
        locator="Abstract and linked report",
    ), coverage_summary=(
        "Evaluate designs against competing quality attributes such as performance, availability, and "
        "modifiability. Justify a trade-off by explaining what improves and what becomes harder."
    )),
)


class ArchitectureCatalogue:
    def lookup(self, query: MaterialQuery) -> MaterialResult:
        if query.subject_tags != ARCHITECTURE_CATALOGUE.subject_tags or query.topic != ARCHITECTURE_CATALOGUE.topic:
            return MaterialResult(status="insufficient_coverage")
        materials = tuple(
            material for material in MATERIALS
            if not query.source_ids or material.source.source_id in query.source_ids
        )
        return MaterialResult(status="found" if materials else "insufficient_coverage", materials=materials)
