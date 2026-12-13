"""Exercise private study provisioning against a disposable simulated service."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/provision-study.py'


def test_provisioning_refreshes_one_private_agent_and_validates_learner_first():
    state = {'agent': None, 'actions': [], 'calls': [], 'fail_action': False}

    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, payload, cookie=None):
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            if cookie:
                self.send_header('Set-Cookie', cookie)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            state['calls'].append((self.command, self.path))
            if self.path == '/chat/api/user':
                self.respond(200, {'id': 'owner'})
            elif self.path == '/chat/api/agents':
                self.respond(200, {'data': [state['agent']] if state['agent'] else []})
            elif self.path == '/chat/api/agents/actions':
                self.respond(200, state['actions'])
            else:
                self.respond(404, {})

        def do_POST(self):
            state['calls'].append((self.command, self.path))
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if self.path == '/learner/auth/session':
                if body['password'] != 'valid-learner-password':
                    self.respond(401, {'error': 'invalid'})
                else:
                    self.respond(200, {}, 'tutoring_session=private-learner-token; Path=/')
            elif self.path == '/chat/api/auth/login':
                self.respond(200, {'token': 'private-chat-token'})
            elif self.path == '/chat/api/agents':
                state['agent'] = {'id': 'agent-id', 'author': 'owner', 'name': body['name']}
                self.respond(200, state['agent'])
            elif self.path == '/chat/api/agents/actions/agent-id':
                if state['fail_action']:
                    self.respond(500, {'echo': body['metadata']['api_key']})
                    return
                assert body['metadata']['api_key'] == 'private-learner-token'
                assert body['metadata']['domain'] == 'http://learner-api:8001'
                spec = json.loads(body['metadata']['raw_spec'])
                assert all(path.startswith('/actions/') for path in spec['paths'])
                if state['actions']:
                    assert body['action_id'] == 'action-id'
                state['actions'] = [{'agent_id': 'agent-id', 'action_id': 'action-id'}]
                self.respond(200, {'ok': True})
            else:
                self.respond(404, {})

        def do_PATCH(self):
            state['calls'].append((self.command, self.path))
            self.rfile.read(int(self.headers['Content-Length']))
            self.respond(200, {'ok': True})

        def log_message(self, *args):
            pass

    server = HTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1',
           'LIBRECHAT_URL': f'http://127.0.0.1:{server.server_port}/chat',
           'LEARNER_API_URL': f'http://127.0.0.1:{server.server_port}/learner',
           'LIBRECHAT_EMAIL': 'synthetic@example.invalid', 'LIBRECHAT_PASSWORD': 'private-chat-password',
           'LEARNER_USERNAME': 'learner', 'LEARNER_PASSWORD': 'invalid'}
    try:
        bad = subprocess.run([sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True, timeout=15)
        assert bad.returncode != 0
        assert state['calls'] == [('POST', '/learner/auth/session')]
        assert 'invalid' not in bad.stdout
        env['LEARNER_PASSWORD'] = 'valid-learner-password'
        for _ in range(2):
            result = subprocess.run([sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True, timeout=15)
            assert result.returncode == 0, result.stderr
            assert 'private-' not in result.stdout + result.stderr
        assert sum(method == 'POST' and path == '/chat/api/agents' for method, path in state['calls']) == 1
        assert sum(method == 'PATCH' and path == '/chat/api/agents/agent-id' for method, path in state['calls']) == 1
        assert len(state['actions']) == 1
        state['fail_action'] = True
        failure = subprocess.run([sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True, timeout=15)
        assert failure.returncode != 0
        assert 'private-learner-token' not in failure.stdout + failure.stderr
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
