"""Provision two private LibreChat agents bound to separate seeded learners."""

import http.cookiejar
import json
import os
import secrets
import urllib.request
from urllib.parse import urlencode
from http.cookies import SimpleCookie

from provision_agents import BASE, LOGIN_FILE, ROOT, action_functions, call

LEARNER_API = "http://127.0.0.1:8001"
AGENT_NAME = "Learning Orchestrator (authenticated study)"
ACCOUNTS = ROOT / ".local" / "learner-accounts.json"
SECOND_LOGIN = ROOT / ".local" / "study-learner-b-login.json"
AGENTS = ROOT / ".local" / "study-agents.json"
ACTION = ROOT / "infra" / "librechat" / "learner-action.json"
INSTRUCTIONS = (
    "Use the authenticated study Actions for learning state. Do not ask for credentials or invent IDs. "
    "Introduce each returned result with its producing role: Planner, Orchestrator, Tutor, or Assessment. "
    "For a teaching turn show the Tutor reply verbatim, preserving every heading, example and paragraph. "
    "List the returned source titles and links after the lesson and show the saved practice separately. "
    "Distinguish public page excerpts and search snippets from approved material when source_use is present. "
    "Never claim to have browsed or read a source that the service did not report. "
    "For a roadmap show every course, milestones and prerequisites. For learner guidance say which objective "
    "the Orchestrator assigned before passing control to the Tutor. "
    "Use a fresh request ID for each new mutation. Reuse an ID only to replay the same action and input. "
    "When previewing a goal, show the saved interpretation and milestones. If they do not match the learner's "
    "goal, explain the mismatch and ask them to choose a supported goal or clarify before publishing. "
    "When the learner asks to publish their first plan, call build_curriculum with the exact preview ID "
    "from the matching preview they approved. Reuse that preview instead of calling preview_goal again. "
    "If the learner does not have a matching preview, explain why publication is blocked. "
    "On first course entry offer start as planned or a familiarity check if the learner has not chosen. "
    "Use open_course with start_as_planned=true for the planned assignment or false for optional familiarity. "
    "If the service returns a pending familiarity question, show it as written and offer to continue as planned. "
    "Use respond_to_familiarity only with the actual learner answer and the exact question ID, or with "
    "continue_as_planned=true if the learner chooses to stop the check. Use the answer verbatim. "
    "Any skipped instruction still counts in the full completion assessment. If next_action is "
    "start_completion_assessment, offer the normal assessment. When the learner says study or review is "
    "finished, call finish_study with the saved assignment revision. If the next action is start_verification, "
    "start a post_remediation_verification only when asked. Keep teaching and discussion in the Tutor "
    "until the learner finishes the chapter. Present any Tutor mini-check as optional ungraded practice. "
    "Do not turn an unfinished tutoring discussion into a formal assessment. "
    "For an active attempt, use get_attempt to restore the exact questions and their public instructions. "
    "Tell the learner when a question requires them to explain their reasoning. "
    "Submit only after the learner explicitly asks to finalize. Pass one answer or an explicit "
    "blank per saved item, with only the learner's own working. Never offer answers or invent completion. "
    "If the learner asks to retry preparation or grading, call retry_assessment with the saved attempt ID "
    "and a request ID for the retry action. The server restores the original inputs. "
    "If the learner explicitly asks to abandon an unsubmitted attempt, call abandon_assessment and use "
    "the returned study state to resume. Never submit on abandonment. "
    "To report a problem, use report_assessment_issue with the saved attempt and exact item IDs and "
    "the learner's own reason. Give the learner the report reference and say it is pending review. "
    "Use the saved grade to explain any review assignment. When asked what to practise for review, "
    "use resume_session and its review_guidance for the next practice step. "
    "Tell the learner when the grade includes a one-item coverage note for an objective. "
    "For a new teaching turn use kind=start only once the familiarity choice is resolved. "
    "When the learner wants to move to the next objective, use advance_objective with the saved active objective ID "
    "and assignment revision. Explain an advance_suggestion and wait for explicit confirmation before advancing. "
    "With a pending exercise, offer to answer it or set it aside. Use its exact ID only if the learner explicitly "
    "chooses to set it aside. If the service asks you to resume, refresh the saved state before any new confirmation. "
    "When the next action is finish_study, say the assignment is ready for the learner to confirm. "
    "If the learner explicitly asks for a different teaching approach, use teach_turn with their exact message "
    "and different_approach=true. The service applies any accepted change on the following teaching turn. "
    "Use resume_session to check the active strategy if asked. "
    "Only submit an exercise answer if the learner gave one, using the exact pending exercise ID. "
    "Use get_active_curriculum to find the latest published plan when starting or resuming study by course name. "
    "Use its exact version and course ID with open_course. Use get_curriculum for a requested earlier version. "
    "For historical results, use the session ID on the older roadmap, then resume_session and get_attempt. "
    "Previously submitted assessments can finish in the earlier version. Use the active plan for new study. "
    "When the learner explicitly asks to replan, load the active roadmap and use their stated reason. "
    "For a changed goal, first preview the new goal. Once they confirm, call replan_curriculum with "
    "the active version, retry-safe request ID, and exact updated preview ID. Use the active plan after publication. "
    "When an Action returns an issue, report its reason and available recovery. "
    "An http_status in the result is the underlying failure status. Do not treat it as success. "
    "Do not ask for a version or session ID you can resolve with these tools. "
    "Show the real pending exercise from the current tool result. An access denial ends that attempt only. "
    "When the learner asks again, including after credentials are refreshed, make a fresh tool call instead "
    "of repeating an earlier denial from chat history. If the fresh call returns 401, explain that the "
    "study credential needs refreshing."
)


def write_private(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as output:
        json.dump(value, output, indent=2)
        output.write("\n")


def opener():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def second_account():
    if SECOND_LOGIN.exists():
        return json.loads(SECOND_LOGIN.read_text())
    credentials = dict(
        email="study-b@localhost.local", username="study_learner_b", name="Study Learner B",
        password=secrets.token_urlsafe(24),
    )
    call(opener(), "POST", "/api/auth/register", {**credentials, "confirm_password": credentials["password"]})
    write_private(SECOND_LOGIN, credentials)
    return credentials


def learner_token(username, password):
    request = urllib.request.Request(
        LEARNER_API + "/auth/session",
        data=json.dumps({"username": username, "password": password}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        cookie = SimpleCookie(response.headers["Set-Cookie"])
        return cookie["tutoring_session"].value


def provision_account(username, credentials, password):
    client = opener()
    login = {k: credentials[k] for k in ("email", "password")}
    token = call(client, "POST", "/api/auth/login", login)["token"]
    agents = call(client, "GET", "/api/agents", token=token)["data"]
    account = call(client, "GET", "/api/user", token=token)
    agent = next((a for a in agents if a["name"] == AGENT_NAME and a.get("author") == account["id"]), None)
    desired = dict(
        name=AGENT_NAME, description="Private study workbench for the assigned seeded learner.",
        instructions=INSTRUCTIONS, provider="Codex", model="gpt-6.2-sol",
    )
    if agent is None:
        agent = call(client, "POST", "/api/agents", {**desired, "tools": []}, token=token)
    else:
        call(client, "PATCH", f"/api/agents/{agent['id']}", desired, token=token)
    actions = call(client, "GET", "/api/agents/actions", token=token)
    existing = next((a for a in actions if a.get("agent_id") == agent["id"]), None)
    spec = json.loads(ACTION.read_text())
    spec["paths"] = {f"/actions{path}": methods for path, methods in spec["paths"].items()}
    payload = {"functions": action_functions(spec), "metadata": {
        "domain": spec["servers"][0]["url"], "raw_spec": json.dumps(spec),
        "auth": {"type": "service_http", "authorization_type": "bearer"},
        "api_key": learner_token(username, password),
    }}
    if existing is not None:
        payload["action_id"] = existing["action_id"]
    call(client, "POST", f"/api/agents/actions/{agent['id']}", payload, token=token)
    query = urlencode({"endpoint": "agents", "agent_id": agent["id"]})
    return {"agent_id": agent["id"], "chat_url": f"{BASE}/c/new?{query}"}


def main():
    accounts = json.loads(ACCOUNTS.read_text())
    local_accounts = {"learner_a": json.loads(LOGIN_FILE.read_text()), "learner_b": second_account()}
    saved = {}
    for username, credentials in local_accounts.items():
        saved[username] = provision_account(username, credentials, accounts[username])
        write_private(AGENTS, saved)
        print(f"Configured private authenticated study agent for {username}")
        print(f"Open as {username}: {saved[username]['chat_url']}")


if __name__ == "__main__":
    main()
