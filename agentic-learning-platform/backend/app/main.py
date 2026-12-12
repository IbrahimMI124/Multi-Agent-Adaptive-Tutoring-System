"""Disposable, deterministic learner flow for the LibreChat workbench.

This is a contract-shaped demo, not the production Orchestrator or Assessment Engine.
The team can replace this module while keeping the documented routes and tests.
"""

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Adaptive Tutoring Prototype", version="0.1.0")

COURSES = [
    {
        "id": "interface_contracts",
        "title": "Interface Contracts",
        "prerequisites": [],
        "objectives": [
            {
                "id": "spec_parts",
                "statement": "Identify a specification's preconditions and postconditions",
                "answer_terms": ["precondition", "postcondition"],
                "alternate_assessment_prompts": (
                    "A library checkout requires an active card and marks the book as checked out on success. "
                    "Classify each condition using interface contract terminology and explain the distinction.",
                    "Canceling a reservation requires a confirmed booking and guarantees an open seat afterward. "
                    "Which condition must the caller satisfy, which must the operation guarantee, and what is each called?",
                ),
            },
            {
                "id": "abstraction",
                "statement": "Explain why an interface hides implementation details",
                "answer_terms": ["implementation", "detail"],
                "alternate_assessment_prompts": (
                    "A playlist library switches from an array to a linked list while preserving the behavior of "
                    "its public add and list operations. Explain why callers can keep using the same interface.",
                    "An image resizing API makes callers pass the offset of a buffer in its private memory layout. "
                    "Explain what the interface could accept instead and why that would help callers.",
                ),
            },
        ],
        "source": "https://ocw.mit.edu/ans7870/6/6.005/s16/classes/07-designing-specs/",
    },
    {
        "id": "architecture_choices",
        "title": "Architecture Choices",
        "prerequisites": ["interface_contracts"],
        "objectives": [
            {
                "id": "tradeoffs",
                "statement": "Compare architecture alternatives using trade-offs",
                "answer_terms": ["trade", "off"],
                "alternate_assessment_prompts": (
                    "An enrollment service can queue requests or handle them synchronously. Explain a trade-off "
                    "in response time or recovery and recommend an option for peak enrollment.",
                    "An inventory team can deploy its system as one service or split it into independently deployable "
                    "services. Explain a trade-off and recommend an option for a team of three.",
                ),
            },
        ],
        "source": "https://mse.s3d.cmu.edu/0_documents/syllabi/sp2024/17633-sp2024-software-architecures-mseprof.pdf",
    },
]


def _database_path() -> Path:
    return Path(os.getenv("DEMO_DB", "/tmp/adaptive-tutoring-demo.db"))


@contextmanager
def _db():
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    try:
        con.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK (id = 1), data TEXT NOT NULL)")
        con.execute("BEGIN IMMEDIATE")
        row = con.execute("SELECT data FROM state WHERE id = 1").fetchone()
        state = json.loads(row[0]) if row else {"operations": {}, "previews": {}, "curriculum": None, "sessions": {}, "attempts": {}, "series": {}, "completed": []}
        yield con, state
        con.execute("INSERT INTO state(id, data) VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET data=excluded.data", (json.dumps(state),))
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def _mutate(action: str, request_id: str, payload: dict, fn):
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    with _db() as (_, state):
        operation = state["operations"].get(request_id)
        if operation:
            if operation["action"] != action or operation["fingerprint"] != fingerprint:
                raise HTTPException(409, "Request ID reused with different input")
            return operation["result"]
        result = fn(state)
        state["operations"][request_id] = {"action": action, "fingerprint": fingerprint, "result": result}
        return result


def _course(course_id: str) -> dict:
    course = next((c for c in COURSES if c["id"] == course_id), None)
    if not course:
        raise HTTPException(404, "Unknown course")
    return course


def _session(state: dict, session_id: str) -> dict:
    session = state["sessions"].get(session_id)
    if not session:
        raise HTTPException(404, "Unknown session")
    return session


def _roadmap(state: dict) -> dict:
    return {"version": 1, "goal": state["curriculum"]["goal"], "courses": [
        {"id": c["id"], "title": c["title"], "prerequisites": c["prerequisites"],
         "available": all(p in state["completed"] for p in c["prerequisites"]),
         "complete": c["id"] in state["completed"],
         "objectives": [{"id": o["id"], "statement": o["statement"]} for o in c["objectives"]], "source": c["source"]}
        for c in COURSES]}


def _normalize_prompt(prompt: str) -> str:
    return " ".join(prompt.casefold().split())


def _assessment_items(state: dict, course: dict, scope: set[str]) -> list[dict]:
    seen = {
        (item["objective_id"], _normalize_prompt(item["prompt"]))
        for attempt in state["attempts"].values()
        if attempt["course_id"] == course["id"]
        for item in attempt["items"]
    }
    items = []
    for objective in course["objectives"]:
        objective_id = objective["id"]
        if objective_id not in scope:
            continue
        prompts = (
            f'{objective["statement"]}. Give a short explanation.',
            *objective["alternate_assessment_prompts"],
        )
        prompt = next(
            (candidate for candidate in prompts if (objective_id, _normalize_prompt(candidate)) not in seen),
            None,
        )
        if prompt is None:
            raise HTTPException(
                409,
                f"No unused assessment task is available for objective {objective_id}. Ask a maintainer to add a fresh task.",
            )
        items.append({"item_id": str(uuid4()), "objective_id": objective_id, "prompt": prompt})
    return items


class Request(BaseModel):
    request_id: str = Field(min_length=1)


class GoalRequest(Request):
    goal: str = Field(min_length=3)


class CurriculumRequest(Request):
    preview_id: str


class FamiliarityRequest(Request):
    skip_objective_ids: list[str] = []


class TurnRequest(Request):
    message: str = "start"
    ask_for_different_approach: bool = False


class AssessmentRequest(Request):
    purpose: str = "course_completion"
    objective_ids: list[str] = []


class SubmissionRequest(Request):
    answers: dict[str, str]


@app.get("/health")
def health():
    return {"status": "ok", "mode": "deterministic_stub"}


@app.post("/goal-previews")
def preview_goal(body: GoalRequest):
    def run(state):
        preview_id = str(uuid4())
        state["previews"][preview_id] = body.goal
        return {"preview_id": preview_id, "goal": body.goal, "direction": "Software architecture foundations", "milestones": ["Specify interfaces", "Compare architectures"]}
    return _mutate("preview_goal", body.request_id, body.model_dump(), run)


@app.post("/curricula")
def build_curriculum(body: CurriculumRequest):
    def run(state):
        goal = state["previews"].get(body.preview_id)
        if not goal:
            raise HTTPException(404, "Unknown preview")
        if state["curriculum"]:
            raise HTTPException(409, "Demo curriculum already published")
        state["curriculum"] = {"version": 1, "goal": goal}
        return _roadmap(state)
    return _mutate("build_curriculum", body.request_id, body.model_dump(), run)


@app.get("/curricula/{version}")
def get_curriculum(version: int):
    with _db() as (_, state):
        if version != 1 or not state["curriculum"]:
            raise HTTPException(404, "Unknown curriculum")
        return _roadmap(state)


@app.post("/curricula/{version}/courses/{course_id}/sessions")
def open_course(version: int, course_id: str, body: Request):
    def run(state):
        if version != 1 or not state["curriculum"]:
            raise HTTPException(404, "Unknown curriculum")
        course = _course(course_id)
        if any(p not in state["completed"] for p in course["prerequisites"]):
            raise HTTPException(409, "Prerequisite course is pending")
        existing = next((s for s in state["sessions"].values() if s["course_id"] == course_id), None)
        if existing:
            return existing
        session = {"session_id": str(uuid4()), "course_id": course_id, "assignment": [o["id"] for o in course["objectives"]], "familiarity_done": False, "ready": False, "turns": [], "review_required": False}
        state["sessions"][session["session_id"]] = session
        return session
    return _mutate("open_course", body.request_id, {**body.model_dump(), "version": version, "course_id": course_id}, run)


@app.get("/sessions/{session_id}")
def resume_session(session_id: str):
    with _db() as (_, state):
        return _session(state, session_id)


@app.post("/sessions/{session_id}/familiarity")
def familiarity(session_id: str, body: FamiliarityRequest):
    def run(state):
        session = _session(state, session_id)
        valid = {o["id"] for o in _course(session["course_id"])["objectives"]}
        if not set(body.skip_objective_ids) <= valid:
            raise HTTPException(400, "Unknown objective")
        if not session["familiarity_done"]:
            session["assignment"] = [x for x in session["assignment"] if x not in body.skip_objective_ids]
            session["familiarity_done"] = True
            if not session["assignment"]:
                session["ready"] = True
        return {"assignment": session["assignment"], "skipped_instruction": body.skip_objective_ids, "course_clearance": False, "next_action": "start_completion_assessment" if session["ready"] else "teach_turn"}
    return _mutate("familiarity", body.request_id, {**body.model_dump(), "session_id": session_id}, run)


@app.post("/sessions/{session_id}/turns")
def teach_turn(session_id: str, body: TurnRequest):
    def run(state):
        session = _session(state, session_id)
        if not session["assignment"]:
            raise HTTPException(409, "No assigned objective")
        objective = next(o for o in _course(session["course_id"])["objectives"] if o["id"] == session["assignment"][0])
        reply = ("Try a concrete example, then explain the general rule. " if body.ask_for_different_approach else "Let's practice. ") + objective["statement"] + "."
        turn = {"turn_id": str(uuid4()), "objective_id": objective["id"], "reply": reply, "source": _course(session["course_id"])["source"], "observation": "practice_only"}
        session["turns"].append({"message": body.message, **turn})
        return turn
    return _mutate("teach_turn", body.request_id, {**body.model_dump(), "session_id": session_id}, run)


@app.post("/sessions/{session_id}/finish-study")
def finish_study(session_id: str, body: Request):
    def run(state):
        session = _session(state, session_id)
        session["ready"] = True
        session["review_required"] = False
        return {"ready": True, "next_action": "start_verification" if session["course_id"] in state["series"] else "start_completion_assessment"}
    return _mutate("finish_study", body.request_id, {**body.model_dump(), "session_id": session_id}, run)


@app.post("/sessions/{session_id}/assessments")
def start_assessment(session_id: str, body: AssessmentRequest):
    def run(state):
        session = _session(state, session_id)
        if not session["ready"] or session["review_required"]:
            raise HTTPException(409, "Review or study is pending")
        course = _course(session["course_id"])
        mandatory = {o["id"] for o in course["objectives"]}
        if body.purpose == "course_completion":
            if session["course_id"] in state["series"]:
                raise HTTPException(409, "Completion series already started")
            scope = mandatory
            state["series"][session["course_id"]] = {"demonstrated": [], "attempts": []}
        elif body.purpose == "post_remediation_verification":
            series = state["series"].get(session["course_id"])
            if not series:
                raise HTTPException(409, "No completion series")
            scope = mandatory - set(series["demonstrated"])
            if not scope:
                raise HTTPException(409, "No outstanding objectives")
        elif body.purpose == "targeted_check":
            scope = set(body.objective_ids)
            if not scope or not scope <= mandatory:
                raise HTTPException(400, "Targeted check needs valid objectives")
        else:
            raise HTTPException(400, "Unknown assessment purpose")
        if any(a["state"] == "open" for a in state["attempts"].values()):
            raise HTTPException(409, "An assessment is already open")
        attempt_id = str(uuid4())
        items = _assessment_items(state, course, scope)
        attempt = {"attempt_id": attempt_id, "course_id": course["id"], "purpose": body.purpose, "state": "open", "items": items, "scope": sorted(scope), "policy_version": "demo-v1", "result": None}
        state["attempts"][attempt_id] = attempt
        if body.purpose != "targeted_check":
            state["series"][course["id"]]["attempts"].append(attempt_id)
        return {k: attempt[k] for k in ("attempt_id", "course_id", "purpose", "state", "items", "scope")}
    return _mutate("start_assessment", body.request_id, {**body.model_dump(), "session_id": session_id}, run)


@app.get("/attempts/{attempt_id}")
def get_attempt(attempt_id: str):
    with _db() as (_, state):
        attempt = state["attempts"].get(attempt_id)
        if not attempt:
            raise HTTPException(404, "Unknown attempt")
        return attempt


@app.post("/attempts/{attempt_id}/submission")
def submit_assessment(attempt_id: str, body: SubmissionRequest):
    def run(state):
        attempt = state["attempts"].get(attempt_id)
        if not attempt:
            raise HTTPException(404, "Unknown attempt")
        if attempt["state"] != "open":
            raise HTTPException(409, "Attempt already closed")
        expected = {item["item_id"] for item in attempt["items"]}
        if set(body.answers) != expected:
            raise HTTPException(400, "Submit one answer or blank for every item")
        course = _course(attempt["course_id"])
        objective_map = {o["id"]: o for o in course["objectives"]}
        evidence = []
        for item in attempt["items"]:
            answer = body.answers[item["item_id"]].lower()
            terms = objective_map[item["objective_id"]]["answer_terms"]
            status = "demonstrated" if all(term in answer for term in terms) else "not_demonstrated"
            evidence.append({"objective_id": item["objective_id"], "status": status, "item_id": item["item_id"], "feedback": "Demo keyword rubric; replace with reviewed criteria."})
        outcome = "passed" if all(e["status"] == "demonstrated" for e in evidence) else "not_passed"
        result = {"attempt_id": attempt_id, "purpose": attempt["purpose"], "outcome": outcome, "objective_evidence": evidence, "course_complete": False}
        attempt["state"] = "graded"
        attempt["result"] = result
        if attempt["purpose"] != "targeted_check":
            series = state["series"][course["id"]]
            series["demonstrated"] = sorted(set(series["demonstrated"]) | {e["objective_id"] for e in evidence if e["status"] == "demonstrated"})
            if all(o["id"] in series["demonstrated"] for o in course["objectives"]):
                if course["id"] not in state["completed"]:
                    state["completed"].append(course["id"])
                result["course_complete"] = True
            else:
                session = next(s for s in state["sessions"].values() if s["course_id"] == course["id"])
                session["review_required"] = True
                session["ready"] = False
                session["assignment"] = [o["id"] for o in course["objectives"] if o["id"] not in series["demonstrated"]]
                result["review_objective_ids"] = session["assignment"]
        return result
    return _mutate("submit_assessment", body.request_id, {**body.model_dump(), "attempt_id": attempt_id}, run)
