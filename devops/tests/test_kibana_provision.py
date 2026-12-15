import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

SCRIPT = Path(__file__).resolve().parents[1] / "k8s/base/provision-kibana.py"


def test_provisioner_creates_linked_dashboard_and_data_view():
    calls = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, payload, self.headers.get("kbn-xsrf")))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")
        def log_message(self, *args):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, timeout=10,
                                env={**os.environ, "KIBANA_URL": f"http://127.0.0.1:{server.server_port}"})
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    assert result.returncode == 0, result.stderr
    assert [path for path, _, _ in calls] == [
        "/api/saved_objects/index-pattern/spe-logs?overwrite=true",
        "/api/saved_objects/visualization/spe-log-events?overwrite=true",
        "/api/saved_objects/dashboard/spe-application-logs?overwrite=true"]
    assert all(xsrf for _, _, xsrf in calls)
    assert calls[0][1]["attributes"]["timeFieldName"] == "@timestamp"
    assert calls[1][1]["references"][0]["id"] == "spe-logs"
    assert calls[2][1]["references"][0]["id"] == "spe-log-events"
    vis = json.loads(calls[1][1]["attributes"]["visState"])
    assert vis["aggs"][1]["params"]["field"] == "@timestamp"
