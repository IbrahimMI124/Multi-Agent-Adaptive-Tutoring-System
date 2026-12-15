import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "vault-secrets.py"


def run_import(tmp_path, secret):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.path == "/v1/secret/data/spe-devops"
            assert self.headers["X-Vault-Token"] == "test-token"
            payload = json.dumps({"data": {"data": secret}}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(payload)
        def log_message(self, *args):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    capture = tmp_path / "capture"
    kubectl = tmp_path / "kubectl"
    kubectl.write_text("#!/usr/bin/env python3\nimport os,sys\nopen(os.environ['CAPTURE'],'a').write(sys.stdin.read()+'\\n')\n")
    kubectl.chmod(0o700)
    env = {**os.environ, "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
           "VAULT_ADDR": f"http://127.0.0.1:{server.server_port}", "VAULT_TOKEN": "test-token",
           "VAULT_SECRET_PATH": "secret/data/spe-devops", "CAPTURE": str(capture)}
    try:
        result = subprocess.run([sys.executable, str(SCRIPT), "test-namespace"], env=env,
                                capture_output=True, text=True, timeout=10)
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    return result, capture


def test_import_writes_two_namespaced_secrets_without_exposing_values(tmp_path):
    import base64
    result, capture = run_import(tmp_path, {"learner_accounts_json": '{"alice":"sensitive-password"}',
                                            "worker_settings_json": '{"PLANNER_API_KEY":"sensitive-key"}'})
    assert result.returncode == 0, result.stderr
    assert "sensitive" not in result.stdout + result.stderr
    documents = [json.loads(x) for x in capture.read_text().splitlines()]
    assert [x["metadata"]["name"] for x in documents] == ["learner-accounts", "worker-settings"]
    assert all(x["metadata"]["namespace"] == "test-namespace" for x in documents)
    assert json.loads(base64.b64decode(documents[0]["data"]["learner-accounts.json"])) == {"alice": "sensitive-password"}
    assert base64.b64decode(documents[1]["data"]["PLANNER_API_KEY"]) == b"sensitive-key"


def test_invalid_worker_settings_fail_before_writing_secrets(tmp_path):
    result, capture = run_import(tmp_path, {"learner_accounts_json": '{"alice":"password"}',
                                            "worker_settings_json": '{"PLANNER_API_KEY":123}'})
    assert result.returncode != 0
    assert not capture.exists()


def test_missing_worker_settings_does_not_overwrite_existing_secret(tmp_path):
    result, capture = run_import(tmp_path, {"learner_accounts_json": '{"alice":"password"}'})
    assert result.returncode == 0, result.stderr
    assert len(capture.read_text().splitlines()) == 1


def test_invalid_account_password_fails_without_writes(tmp_path):
    result, capture = run_import(tmp_path, {"learner_accounts_json": '{"alice":42}'})
    assert result.returncode != 0
    assert not capture.exists()
