"""Contract-level smoke checks for the disposable LibreChat workbench backend."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_DB", str(tmp_path / "demo.db"))
    return TestClient(app)


def post(client, path, **fields):
    response = client.post(path, json={"request_id": str(uuid4()), **fields})
    assert response.status_code == 200, response.text
    return response.json()


def prepare(client):
    preview = post(client, "/goal-previews", goal="Learn software architecture")
    roadmap = post(client, "/curricula", preview_id=preview["preview_id"])
    return roadmap


def test_two_course_completion_with_review_and_verification(client):
    roadmap = prepare(client)
    assert len(roadmap["courses"]) == 2
    assert roadmap["courses"][1]["available"] is False
    assert client.post("/curricula/1/courses/architecture_choices/sessions", json={"request_id": "locked"}).status_code == 409

    session = post(client, "/curricula/1/courses/interface_contracts/sessions")
    sid = session["session_id"]
    familiarity = post(client, f"/sessions/{sid}/familiarity", skip_objective_ids=["spec_parts"])
    assert familiarity["course_clearance"] is False
    assert client.get("/curricula/1").json()["courses"][1]["available"] is False
    turn = post(client, f"/sessions/{sid}/turns", message="start", ask_for_different_approach=True)
    assert turn["objective_id"] == "abstraction"
    assert "concrete example" in turn["reply"]
    post(client, f"/sessions/{sid}/finish-study")

    attempt = post(client, f"/sessions/{sid}/assessments", purpose="course_completion")
    assert len(attempt["items"]) == 2
    saved = client.get(f"/attempts/{attempt['attempt_id']}").json()
    assert saved["items"] == attempt["items"]
    answers = {item["item_id"]: ("precondition and postcondition" if item["objective_id"] == "spec_parts" else "") for item in attempt["items"]}
    request = {"request_id": "submit-first", "answers": answers}
    result = client.post(f"/attempts/{attempt['attempt_id']}/submission", json=request).json()
    assert result["outcome"] == "not_passed"
    assert result["review_objective_ids"] == ["abstraction"]
    assert result["course_complete"] is False
    assert client.post(f"/attempts/{attempt['attempt_id']}/submission", json=request).json() == result
    assert client.get("/curricula/1").json()["courses"][1]["available"] is False

    review = post(client, f"/sessions/{sid}/turns", message="Please review the gap")
    assert review["objective_id"] == "abstraction"
    post(client, f"/sessions/{sid}/finish-study")
    verification = post(client, f"/sessions/{sid}/assessments", purpose="post_remediation_verification")
    assert verification["scope"] == ["abstraction"]
    initial_prompt = next(item["prompt"] for item in attempt["items"] if item["objective_id"] == "abstraction")
    assert verification["items"][0]["prompt"] != initial_prompt
    assert client.get(f"/attempts/{verification['attempt_id']}").json()["items"] == verification["items"]
    verified = post(client, f"/attempts/{verification['attempt_id']}/submission", answers={
        verification["items"][0]["item_id"]: "Callers rely on the operations and their behavior. The storage type is an implementation detail.",
    })
    assert verified["course_complete"] is True
    assert client.get("/curricula/1").json()["courses"][1]["available"] is True
    second = post(client, "/curricula/1/courses/architecture_choices/sessions")
    assert second["course_id"] == "architecture_choices"


def test_assessment_uses_fresh_tasks_across_purposes_until_exhausted(client):
    prepare(client)
    session = post(client, "/curricula/1/courses/interface_contracts/sessions")
    session_path = f"/sessions/{session['session_id']}"
    assessment_path = f"{session_path}/assessments"
    prompts = set()

    for payload in (
        {"purpose": "targeted_check", "objective_ids": ["abstraction"]},
        {"purpose": "course_completion"},
        {"purpose": "post_remediation_verification"},
    ):
        post(client, f"{session_path}/finish-study")
        request = {"request_id": f"start-{payload['purpose']}", **payload}
        attempt = post(client, assessment_path, **request)
        item = next(item for item in attempt["items"] if item["objective_id"] == "abstraction")
        assert item["prompt"] not in prompts
        prompts.add(item["prompt"])
        assert post(client, assessment_path, **request) == attempt
        answers = {
            item["item_id"]: "precondition and postcondition" if item["objective_id"] == "spec_parts" else ""
            for item in attempt["items"]
        }
        post(client, f"/attempts/{attempt['attempt_id']}/submission", answers=answers)

    post(client, f"{session_path}/finish-study")
    exhausted = client.post(assessment_path, json={
        "request_id": "no-fresh-task", "purpose": "post_remediation_verification",
    })
    assert exhausted.status_code == 409
    assert "No unused assessment task" in exhausted.json()["detail"]
    assert client.get("/curricula/1").json()["courses"][1]["available"] is False


def test_targeted_check_cannot_clear_prerequisite(client):
    prepare(client)
    session = post(client, "/curricula/1/courses/interface_contracts/sessions")
    sid = session["session_id"]
    post(client, f"/sessions/{sid}/finish-study")
    attempt = post(client, f"/sessions/{sid}/assessments", purpose="targeted_check", objective_ids=["spec_parts"])
    result = post(client, f"/attempts/{attempt['attempt_id']}/submission", answers={attempt["items"][0]["item_id"]: "precondition and postcondition"})
    assert result["outcome"] == "passed"
    assert result["course_complete"] is False
    assert client.get("/curricula/1").json()["courses"][1]["available"] is False


def test_skip_all_instruction_offers_full_assessment_without_unlock(client):
    prepare(client)
    session = post(client, "/curricula/1/courses/interface_contracts/sessions")
    sid = session["session_id"]
    familiarity = post(client, f"/sessions/{sid}/familiarity", skip_objective_ids=["spec_parts", "abstraction"])
    assert familiarity["next_action"] == "start_completion_assessment"
    assert client.get("/curricula/1").json()["courses"][1]["available"] is False
    attempt = post(client, f"/sessions/{sid}/assessments", purpose="course_completion")
    assert attempt["scope"] == ["abstraction", "spec_parts"]


def test_request_id_conflict_and_attempt_resume(client):
    preview = post(client, "/goal-previews", goal="Learn software architecture")
    replay = client.post("/goal-previews", json={"request_id": "same", "goal": "Learn testing"})
    assert replay.status_code == 200
    assert client.post("/goal-previews", json={"request_id": "same", "goal": "Learn something else"}).status_code == 409
    post(client, "/curricula", preview_id=preview["preview_id"])
    session = post(client, "/curricula/1/courses/interface_contracts/sessions")
    post(client, f"/sessions/{session['session_id']}/finish-study")
    attempt = post(client, f"/sessions/{session['session_id']}/assessments")
    with TestClient(app) as restarted:
        assert restarted.get(f"/attempts/{attempt['attempt_id']}").json()["items"] == attempt["items"]
