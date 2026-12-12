"""Synthetic two-course seed shared by the workbench and its tests."""

from .contracts.models import (
    Course, CurriculumProposal, Demonstration, Milestone, Objective, Outcome,
    Prerequisite, PublishedCurriculum, SourceReference, Topic,
)

SPEC_SOURCE = SourceReference(
    source_id="mit-designing-specs", title="Designing Specifications",
    institution="MIT OpenCourseWare",
    url="https://ocw.mit.edu/ans7870/6/6.005/s16/classes/07-designing-specs/",
    locator="Preconditions and postconditions",
)
ARCH_SOURCE = SourceReference(
    source_id="cmu-architecture", title="Software Architecture Syllabus",
    institution="Carnegie Mellon University",
    url="https://mse.s3d.cmu.edu/0_documents/syllabi/sp2024/17633-sp2024-software-architecures-mseprof.pdf",
)

CONTRACTS = Course(
    id="interface_contracts", title="Interface Contracts",
    purpose="Understand the guarantees a software interface makes.",
    outcomes=(Outcome(id="specify", statement="Explain an interface contract"),),
    sources=(SPEC_SOURCE,),
    topics=(Topic(id="specifications", title="Specifications", priority="mandatory", sources=(SPEC_SOURCE,)),),
    objectives=(
        Objective(
            id="spec_parts", course_id="interface_contracts", topic_ids=("specifications",),
            outcome_ids=("specify",), statement="Explain preconditions and postconditions",
            depth="explain", priority="mandatory",
            demonstration=Demonstration(task_form="explain", reasoning_required=True), sources=(SPEC_SOURCE,),
        ),
        Objective(
            id="abstraction", course_id="interface_contracts", topic_ids=("specifications",),
            outcome_ids=("specify",), statement="Explain what a caller can rely on",
            depth="explain", priority="mandatory",
            demonstration=Demonstration(task_form="explain", reasoning_required=True), sources=(SPEC_SOURCE,),
        ),
    ),
)
ARCHITECTURE = Course(
    id="architecture_choices", title="Architecture Choices",
    purpose="Compare two designs by their trade-offs.",
    outcomes=(Outcome(id="compare_designs", statement="Justify a design choice"),),
    sources=(ARCH_SOURCE,),
    topics=(Topic(id="tradeoffs", title="Trade-offs", priority="mandatory", sources=(ARCH_SOURCE,)),),
    objectives=(Objective(
        id="justify_choice", course_id="architecture_choices", topic_ids=("tradeoffs",),
        outcome_ids=("compare_designs",), statement="Compare alternatives using a quality attribute",
        depth="analyze", priority="mandatory",
        demonstration=Demonstration(task_form="justify", reasoning_required=True), sources=(ARCH_SOURCE,),
    ),),
)
PROPOSAL = CurriculumProposal(
    goal="Learn software architecture", direction="Software architecture foundations",
    milestones=(Milestone(id="route", description="Specify interfaces and compare designs",
                          course_ids=(CONTRACTS.id, ARCHITECTURE.id)),),
    courses=(CONTRACTS, ARCHITECTURE),
    prerequisites=(Prerequisite(
        upstream_course_id=CONTRACTS.id, downstream_course_id=ARCHITECTURE.id,
        upstream_objective_ids=("spec_parts",), reason="Fixture inference about required background",
        sources=(SPEC_SOURCE, ARCH_SOURCE), academic_inference=True,
    ),),
)
PLAN = PublishedCurriculum(version=1, proposal=PROPOSAL)
