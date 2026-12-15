"""Exercise account isolation and the public entry, teach, and resume API."""

import pytest
from fastapi.testclient import TestClient

from app.api.learner_app import create_learner_app
from app.api.users import COOKIE
from app.db.database import OrchestratorDatabase
from app.agents.assessment.workbench import WorkbenchAssessment
from app.agents.planner.workbench import WorkbenchPlanner
from app.agents.tutor.workbench import WorkbenchTutor
from .fakes.planner import FixturePlanner

ACCOUNTS = {"learner_a": "fixture-secret-a", "learner_b": "fixture-secret-b"}


@pytest.fixture
def api(tmp_path):
    db = OrchestratorDatabase(tmp_path / "owned.sqlite3")
    return create_learner_app(db, ACCOUNTS, WorkbenchPlanner(), WorkbenchTutor(), WorkbenchAssessment()), db


def sign_in(client, username):
    response = client.post("/auth/session", json={"username": username, "password": ACCOUNTS[username]})
    assert response.status_code == 204
    assert "HttpOnly" in response.headers["set-cookie"] and "SameSite=strict" in response.headers["set-cookie"]


def test_two_signed_in_learners_do_not_share_curricula_or_sessions(api):
    app, _ = api
    with TestClient(app) as a, TestClient(app) as b:
        sign_in(a, "learner_a")
        sign_in(b, "learner_b")
        preview = a.post("/goal-previews", json={"request_id": "preview", "goal": "Software architecture"}).json()
        selection = {"request_id": "build", "preview_id": preview["preview_id"]}
        assert b.post("/curricula", json=selection).status_code == 404
        route = a.post("/curricula", json=selection)
        assert route.status_code == 200, route.text
        assert route.json()["curriculum"]["version"] == 1
        assert b.get("/curricula/1").status_code == 404

        entry = "/curricula/1/courses/interface_contracts/sessions"
        entry_input = {"request_id": "enter", "start_as_planned": True}
        assert b.post(entry, json=entry_input).status_code == 404
        locked = a.post("/curricula/1/courses/architecture_choices/sessions", json=entry_input)
        assert locked.status_code == 409
        assert locked.json()["issue"]["affected_refs"] == ["interface_contracts"]
        opened = a.post(entry, json=entry_input).json()
        sid = opened["session_id"]
        start = {"request_id": "first", "kind": "start"}
        turn = a.post(f"/sessions/{sid}/turns", json=start)
        assert turn.status_code == 200, turn.text
        exercise = turn.json()["pending_exercise"]
        resumed = a.get(f"/sessions/{sid}")
        assert resumed.headers["Cache-Control"] == "no-store"
        assert exercise["id"] == resumed.json()["pending_exercise"]["id"]
        assert resumed.json()["assignment_revision"] == opened["assignment_revision"]
        assert resumed.json()["next_action"] == "answer_exercise"
        assert resumed.json() == a.post(entry, json={**entry_input, "request_id": "reopen"}).json()
        assert "context" not in resumed.json() and "observations" not in turn.json()

        assert b.get(f"/sessions/{sid}").status_code == 404
        assert b.post(f"/sessions/{sid}/turns", json=start).status_code == 404
        forged = b.post(f"/sessions/{sid}/turns", json={**start, "learner_id": "learner_a"})
        assert forged.status_code == 422
        assert a.get(f"/sessions/{sid}").json() == resumed.json()

        other_goal = "Design reliable software interfaces"
        other_preview = b.post("/goal-previews", json={"request_id": "preview", "goal": other_goal}).json()
        assert b.post("/curricula", json={**selection, "preview_id": other_preview["preview_id"]}).status_code == 200
        assert b.get("/curricula/1").json()["curriculum"]["proposal"]["goal"] == other_goal
        assert b.post(entry, json=entry_input).json()["session_id"] != sid


def test_unauthenticated_and_cross_origin_mutations_are_rejected_and_logout_revokes(api):
    app, _ = api
    with TestClient(app) as browser, TestClient(app) as action:
        payload = {"request_id": "one", "goal": "Software architecture"}
        assert browser.post("/goal-previews", json=payload).status_code == 401
        assert browser.post("/auth/session", json={"username": "learner_a", "password": "wrong"}).status_code == 401
        sign_in(browser, "learner_a")
        token = browser.cookies.get(COOKIE)
        binding = {"Authorization": f"Bearer {token}"}
        rejected = browser.post("/goal-previews", json=payload, headers={"Origin": "https://foreign.test"})
        assert rejected.status_code == 403
        assert action.post("/goal-previews", json=payload, headers=binding).status_code == 200
        assert browser.delete("/auth/session").status_code == 204
        assert action.post("/goal-previews", json=payload, headers=binding).status_code == 401


def test_workbench_cannot_publish_or_replan_from_an_old_off_topic_preview(api):
    app, db = api
    old_app = create_learner_app(db, ACCOUNTS, FixturePlanner(), WorkbenchTutor(), WorkbenchAssessment())
    with TestClient(old_app) as previous:
        sign_in(previous, "learner_a")
        result = previous.post("/goal-previews", json={
            "request_id": "old-preview", "goal": "Learn model compression",
        })
        assert result.status_code == 200
        stale_id = result.json()["preview_id"]

    with TestClient(app) as client:
        sign_in(client, "learner_a")
        publish = client.post("/curricula", json={"request_id": "publish-old", "preview_id": stale_id})
        assert publish.status_code == 422 and publish.json()["issue"]["code"] == "insufficient_coverage"
        supported = client.post("/goal-previews", json={
            "request_id": "supported-preview", "goal": "Learn software architecture",
        }).json()
        assert client.post("/curricula", json={
            "request_id": "publish-supported", "preview_id": supported["preview_id"],
        }).status_code == 200
        replan = client.post("/curricula/1/replan", json={
            "request_id": "replan-old", "reason": "Change subject", "updated_preview_id": stale_id,
        })
        assert replan.status_code == 422 and replan.json()["issue"]["code"] == "insufficient_coverage"
        assert client.get("/curricula/active").json()["curriculum"]["version"] == 1


def test_expired_session_and_required_entry_choice(api):
    app, db = api
    with TestClient(app) as learner:
        sign_in(learner, "learner_a")
        entry = "/curricula/1/courses/interface_contracts/sessions"
        assert learner.post(entry, json={"request_id": "enter"}).status_code == 422
        with db.transaction(write=True) as sql:
            sql.execute("UPDATE learner_sessions SET expires_at = 0")
        assert learner.get("/curricula/1").status_code == 401


def test_familiarity_is_owned_and_all_skipped_points_to_completion_without_unlock(api):
    app, _ = api
    with TestClient(app) as a, TestClient(app) as b:
        sign_in(a, "learner_a")
        sign_in(b, "learner_b")
        preview = a.post("/goal-previews", json={"request_id": "preview", "goal": "Software architecture"}).json()
        assert a.post("/curricula", json={"request_id":"publish", "preview_id":preview["preview_id"]}).status_code == 200
        entry = a.post("/curricula/1/courses/interface_contracts/sessions",
                       json={"request_id": "enter", "start_as_planned": False})
        assert entry.status_code == 200, entry.text
        state = entry.json()
        assert state["next_action"] == "respond_to_familiarity"
        sid = state["session_id"]
        question = state["familiarity_question"]
        path = f"/sessions/{sid}/familiarity"
        answer = {"request_id": "answer", "question_id": question["id"], "answer": "both"}
        assert b.post(path, json=answer).status_code == 404
        assert a.get(f"/sessions/{sid}").json()["familiarity_question"] == question
        result = a.post(path, json=answer)
        assert result.status_code == 200, result.text
        result = result.json()
        assert result["objective_id"] is None and result["assignment_objective_ids"] == []
        assert result["skipped_instruction_objective_ids"] == ["spec_parts", "abstraction"]
        assert result["next_action"] == "start_completion_assessment"
        assert a.post(f"/sessions/{sid}/turns", json={"request_id":"teach", "kind":"start"}).status_code == 409
        courses = a.get("/curricula/1").json()["courses"]
        assert courses[1]["available"] is False
        assert set(courses[0]["course"]["objectives"][i]["id"] for i in (0, 1)) == set(result["skipped_instruction_objective_ids"])
