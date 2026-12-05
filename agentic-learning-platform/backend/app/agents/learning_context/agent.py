"""Pure projections and updates. The Orchestrator persists accepted records."""

from .schemas import ContextRecord, Summary, SummaryProposal, TutorContext
from ...contracts.events import Evidence, TranscriptTurn


def tutor_snapshot(record: ContextRecord, objective_ids: frozenset[str]) -> TutorContext:
    scoped = tuple(
        e for e in record.evidence
        if e.curriculum_version == record.curriculum_version
        and e.course_id == record.course_id and e.objective_id in objective_ids
    )
    corrected = {eid for e in scoped if e.kind == "self_report" for eid in e.corrects_ids}
    scoped_turns = tuple(t for t in record.transcript if t.objective_id in objective_ids)
    summary = record.summary
    if summary is not None:
        cursor = next((i for i, t in enumerate(record.transcript) if t.turn_id == summary.through_turn_id), None)
        if (
            summary.session_id != record.session_id or cursor is None
            or any(t.objective_id not in objective_ids for t in record.transcript[:cursor + 1])
        ):
            summary = None
        else:
            scoped_turns = tuple(t for t in record.transcript[cursor + 1:] if t.objective_id in objective_ids)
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
    current = record.summary
    revision = current.revision if current else 0
    turns = {turn.turn_id: i for i, turn in enumerate(record.transcript)}
    if (
        proposal.session_id != record.session_id
        or proposal.base_revision != revision
        or proposal.through_turn_id not in turns
        or (current and turns[proposal.through_turn_id] <= turns[current.through_turn_id])
    ):
        raise ValueError("Summary does not match the current session, revision, or turn range")
    return record.model_copy(update={"summary": Summary(
        session_id=record.session_id, revision=revision + 1,
        through_turn_id=proposal.through_turn_id, text=proposal.text,
    )})
