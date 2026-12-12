"""Expose the workbench course seed to the offline component tests."""

from app.seed_curriculum import ARCH_SOURCE, ARCHITECTURE, CONTRACTS, PLAN, PROPOSAL, SPEC_SOURCE

__all__ = ["ARCH_SOURCE", "ARCHITECTURE", "CONTRACTS", "PLAN", "PROPOSAL", "SPEC_SOURCE"]


def draft_route():
    def with_sources(record, *omit, topic_level=False):
        return {
            **record.model_dump(mode="json", exclude={"sources", *omit}),
            "source_ids": [
                "cmu-sei-architecture-tradeoffs" if topic_level and source.source_id == "cmu-architecture"
                else source.source_id for source in record.sources
            ],
        }

    return {
        "milestones": [milestone.model_dump(mode="json") for milestone in PROPOSAL.milestones],
        "prerequisites": [with_sources(edge) for edge in PROPOSAL.prerequisites],
        "courses": [
            {
                **with_sources(course, "topics", "objectives"),
                "topics": [with_sources(topic, topic_level=True) for topic in course.topics],
                "objectives": [
                    with_sources(objective, "course_id", topic_level=True) for objective in course.objectives
                ],
            }
            for course in PROPOSAL.courses
        ],
    }
