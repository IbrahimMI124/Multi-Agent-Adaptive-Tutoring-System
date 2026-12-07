"""Pure projections and updates. The Orchestrator persists accepted records."""

from .schemas import ContextRecord, Summary, SummaryProposal, TutorContext
from ...contracts.events import Evidence, TranscriptTurn

SUMMARY_TURN_LIMIT = 12
SUMMARY_CHARACTER_BUDGET = 12000


def tutor_snapshot(record: ContextRecord, objective_ids: frozenset[str]) -> TutorContext:
    scoped = tuple(
        e for e in record.evidence
        if e.curriculum_version == record.curriculum_version
        and e.course_id == record.course_id and e.objective_id in objective_ids
    )
    corrected = {eid for e in scoped if e.kind == "self_report" for eid in e.corrects_ids}
    scoped_turns = tuple(t for t in record.transcript if t.objective_id in objective_ids)
    summary = record.summary
    if len(objective_ids) == 1:
        summary = objective_summary(record, next(iter(objective_ids))) or summary
    if summary is not None:
        summary_turns = record.transcript if summary.objective_id is None else scoped_turns
        cursor = next((i for i, t in enumerate(summary_turns) if t.turn_id == summary.through_turn_id), None)
        if (
            summary.session_id != record.session_id or cursor is None
            or any(t.objective_id not in objective_ids for t in summary_turns[:cursor + 1])
        ):
            summary = None
        else:
            scoped_turns = tuple(t for t in summary_turns[cursor + 1:] if t.objective_id in objective_ids)
    return TutorContext(
        preferences=record.preferences,
        evidence=tuple(e for e in scoped if e.kind != "self_report" or e.id not in corrected),
        summary=summary,
        recent_turns=scoped_turns,
    )


def append_evidence(record: ContextRecord, entries: tuple[Evidence, ...]) -> ContextRecord:
    if any(e.curriculum_version != record.curriculum_version or e.course_id != record.course_id for e in entries):
        raise ValueError("Evidence is outside this context record")
    saved = {e.id: e for e in record.evidence}
    for entry in entries:
        previous = saved.get(entry.id)
        if previous is not None and previous != entry:
            raise ValueError("Evidence ID was reused with different content")
        saved[entry.id] = entry
    return record.model_copy(update={"evidence": tuple(saved.values())})


def append_turn(record: ContextRecord, turn: TranscriptTurn, evidence: tuple[Evidence, ...]) -> ContextRecord:
    if any(
        e.kind != "tutor_observation" or e.origin_id != turn.turn_id
        or e.curriculum_version != record.curriculum_version or e.course_id != record.course_id
        or e.objective_id != turn.objective_id
        for e in evidence
    ):
        raise ValueError("Tutor evidence is outside the accepted turn")
    if any(saved.turn_id == turn.turn_id for saved in record.transcript):
        raise ValueError("Turn already committed")
    updated = append_evidence(record, evidence)
    return updated.model_copy(update={"transcript": (*record.transcript, turn)})


def accept_summary(record: ContextRecord, proposal: SummaryProposal) -> ContextRecord:
    objective_id = proposal.objective_id
    current = record.summary if objective_id is None else objective_summary(record, objective_id)
    revision = current.revision if current else 0
    turns = {
        turn.turn_id: i for i, turn in enumerate(record.transcript)
        if objective_id is None or turn.objective_id == objective_id
    }
    if (
        proposal.session_id != record.session_id
        or proposal.base_revision != revision
        or proposal.through_turn_id not in turns
        or (current and turns[proposal.through_turn_id] <= turns.get(current.through_turn_id, -1))
    ):
        raise ValueError("Summary does not match the current session, revision, or turn range")
    accepted = Summary(
        session_id=record.session_id, revision=revision + 1,
        through_turn_id=proposal.through_turn_id, text=proposal.text, objective_id=objective_id,
    )
    if objective_id is None:
        return record.model_copy(update={"summary": accepted})
    remaining = tuple(summary for summary in record.objective_summaries if summary.objective_id != objective_id)
    return record.model_copy(update={"objective_summaries": (*remaining, accepted)})


def objective_summary(record: ContextRecord, objective_id: str) -> Summary | None:
    return next((summary for summary in record.objective_summaries if summary.objective_id == objective_id), None)


def refresh_summary(record: ContextRecord, objective_id: str) -> ContextRecord:
    """Summarize accepted dialogue with short excerpts from the current objective."""
    current = objective_summary(record, objective_id)
    unsummarized = []
    for turn in reversed(record.transcript):
        if current is not None and turn.turn_id == current.through_turn_id:
            break
        if turn.objective_id == objective_id:
            unsummarized.append(turn)
    if not unsummarized or (
        len(unsummarized) < SUMMARY_TURN_LIMIT
        and sum(len(turn.learner_input) + len(turn.reply) for turn in unsummarized) < SUMMARY_CHARACTER_BUDGET
    ):
        return record

    excerpts = current.text.splitlines() if current else []
    for turn in reversed(unsummarized[:4]):
        learner = " ".join(turn.learner_input.split())[:160] or "Started instruction."
        tutor = " ".join(turn.reply.split())[:160]
        excerpts.append(f"Learner: {learner} | Tutor: {tutor}")
    return accept_summary(record, SummaryProposal(
        session_id=record.session_id, base_revision=current.revision if current else 0,
        through_turn_id=unsummarized[0].turn_id, text="\n".join(excerpts[-4:]), objective_id=objective_id,
    ))
