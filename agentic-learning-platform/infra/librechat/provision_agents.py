"""Create a local LibreChat account and four replaceable demo agents.

Run after bootstrap.sh. The generated password stays in .local/workbench-login.json.
"""

import http.cookiejar
import json
import secrets
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOGIN_FILE = ROOT / ".local" / "workbench-login.json"
KEY_FILE = ROOT / ".local" / "workbench-agent-key.json"
AGENTS_FILE = Path(__file__).with_name("agents.json")
ACTION_FILE = Path(__file__).with_name("workbench-action.json")
BASE = "http://127.0.0.1:3080"


def call(opener, method, path, data=None, token=None):
    body = None if data is None else json.dumps(data).encode()
    headers = {
        "Content-Type": "application/json",
        "Origin": BASE,
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE + path, data=body, headers=headers, method=method)
    try:
        with opener.open(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise SystemExit(f"{method} {path}: HTTP {error.code}: {error.read().decode()[:400]}") from error


def action_functions(spec):
    functions = []
    for path, methods in spec["paths"].items():
        for operation in methods.values():
            body_schema = operation.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema", {})
            params = operation.get("parameters", [])
            schema = {
                "type": "object",
                "properties": {**{p["name"]: p["schema"] for p in params}, **body_schema.get("properties", {})},
                "required": list(dict.fromkeys([p["name"] for p in params if p.get("required")] + body_schema.get("required", []))),
            }
            functions.append({"type": "function", "function": {"name": operation["operationId"], "description": operation["summary"], "parameters": schema}})
    return functions


def main():
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    if LOGIN_FILE.exists():
        credentials = json.loads(LOGIN_FILE.read_text())
    else:
        credentials = {
            "email": "demo@localhost.local",
            "username": "demo_tutor",
            "name": "Demo Tutor",
            "password": secrets.token_urlsafe(24),
        }
        call(opener, "POST", "/api/auth/register", {**credentials, "confirm_password": credentials["password"]})
        LOGIN_FILE.write_text(json.dumps(credentials, indent=2) + "\n")
        LOGIN_FILE.chmod(0o600)
    auth = call(opener, "POST", "/api/auth/login", {"email": credentials["email"], "password": credentials["password"]})
    token = auth.get("token") or auth.get("accessToken")
    existing = call(opener, "GET", "/api/agents", token=token)
    entries = existing.get("data", existing if isinstance(existing, list) else [])
    existing_by_name = {a.get("name"): a for a in entries}
    for spec in json.loads(AGENTS_FILE.read_text()):
        if spec["name"] in existing_by_name:
            print(f"Exists: {spec['name']}")
            agent_id = existing_by_name[spec["name"]]["id"]
            current = call(opener, "GET", f"/api/agents/{agent_id}/expanded", token=token)
            if current.get("instructions") != spec["instructions"]:
                call(opener, "PATCH", f"/api/agents/{agent_id}", {"instructions": spec["instructions"]}, token=token)
                print(f"Updated instructions: {spec['name']}")
            continue
        agent = call(opener, "POST", "/api/agents", {**spec, "provider": "Codex", "model": "gpt-6.2-sol", "tools": []}, token=token)
        existing_by_name[spec["name"]] = agent
        print(f"Created: {agent.get('name', spec['name'])} ({agent.get('id', '?')})")
    orchestrator = existing_by_name["Learning Orchestrator (demo)"]
    actions = call(opener, "GET", "/api/agents/actions", token=token)
    spec = json.loads(ACTION_FILE.read_text())
    functions = action_functions(spec)
    existing_action = next((a for a in actions if a.get("agent_id") == orchestrator["id"]), None)
    old_spec = existing_action.get("metadata", {}).get("raw_spec") if existing_action else None
    if not existing_action or old_spec != json.dumps(spec):
        payload = {"functions": functions, "metadata": {"domain": "http://prototype:8000", "raw_spec": json.dumps(spec)}}
        if existing_action:
            payload["action_id"] = existing_action["action_id"]
        call(opener, "POST", f"/api/agents/actions/{orchestrator['id']}", payload, token=token)
        print("Attached or updated full prototype workflow Action on Orchestrator")
    if not KEY_FILE.exists():
        api_key = call(opener, "POST", "/api/api-keys", {"name": "Local workflow smoke tests"}, token=token)
        KEY_FILE.write_text(json.dumps({"key": api_key["key"]}) + "\n")
        KEY_FILE.chmod(0o600)
        print("Created local agent API key for smoke tests")
    print("Open http://localhost:3080 and sign in with credentials from .local/workbench-login.json")


if __name__ == "__main__":
    main()
