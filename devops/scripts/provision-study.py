#!/usr/bin/env python3
"""Bind one existing LibreChat account to its own learner account and study action.

Credentials are read from environment variables, never command-line arguments.
Re-run to refresh the short-lived learner action credential.
"""
import http.cookiejar
from http.cookies import SimpleCookie
import json
import os
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'agentic-learning-platform/infra/librechat'))
import provision_agents
from provision_agents import action_functions, call as librechat_call
from provision_study import AGENT_NAME, INSTRUCTIONS


def required(name):
    value = os.environ.get(name, '')
    if not value:
        raise SystemExit(f'Missing required environment variable: {name}')
    return value


def call(client, method, path, data=None, token=None):
    # The upstream helper includes response bodies in errors; an action endpoint
    # could echo its credential, so keep those bodies out of logs.
    try:
        return librechat_call(client, method, path, data, token)
    except SystemExit:
        raise SystemExit(f'LibreChat {method} {path} failed; check service configuration and logs.') from None


def main():
    base = os.environ.get('LIBRECHAT_URL', 'http://127.0.0.1:13080').rstrip('/')
    learner_url = os.environ.get('LEARNER_API_URL', 'http://127.0.0.1:18081').rstrip('/')
    provider = os.environ.get('STUDY_MODEL_PROVIDER', 'openAI')
    model = os.environ.get('STUDY_MODEL', 'gpt-4o-mini')
    email = required('LIBRECHAT_EMAIL')
    chat_password = required('LIBRECHAT_PASSWORD')
    learner_username = required('LEARNER_USERNAME')
    learner_password = required('LEARNER_PASSWORD')
    request = urllib.request.Request(learner_url + '/auth/session', method='POST',
        data=json.dumps({'username': learner_username, 'password': learner_password}).encode(),
        headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=15) as response:
        cookie = SimpleCookie(response.headers['Set-Cookie'])
        learner_token = cookie['tutoring_session'].value
    provision_agents.BASE = base
    client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    auth = call(client, 'POST', '/api/auth/login', {'email': email, 'password': chat_password})
    token = auth.get('token') or auth.get('accessToken')
    if not token:
        raise SystemExit('LibreChat did not return an access token')
    account = call(client, 'GET', '/api/user', token=token)
    entries = call(client, 'GET', '/api/agents', token=token)['data']
    existing = next((a for a in entries if a.get('name') == AGENT_NAME and a.get('author') == account['id']), None)
    desired = {'name': AGENT_NAME, 'description': 'Private study workbench for the assigned learner.',
               'instructions': INSTRUCTIONS, 'provider': provider, 'model': model}
    if existing:
        agent = existing
        call(client, 'PATCH', f"/api/agents/{agent['id']}", desired, token=token)
    else:
        agent = call(client, 'POST', '/api/agents', {**desired, 'tools': []}, token=token)
    actions = call(client, 'GET', '/api/agents/actions', token=token)
    action = next((a for a in actions if a.get('agent_id') == agent['id']), None)
    spec = json.loads((ROOT / 'agentic-learning-platform/infra/librechat/learner-action.json').read_text())
    spec['paths'] = {f'/actions{path}': methods for path, methods in spec['paths'].items()}
    spec['servers'] = [{'url': os.environ.get('LEARNER_ACTION_URL', 'http://learner-api:8001').rstrip('/')}]
    payload = {'functions': action_functions(spec), 'metadata': {'domain': spec['servers'][0]['url'],
        'raw_spec': json.dumps(spec), 'auth': {'type': 'service_http', 'authorization_type': 'bearer'},
        'api_key': learner_token}}
    if action:
        payload['action_id'] = action['action_id']
    call(client, 'POST', f"/api/agents/actions/{agent['id']}", payload, token=token)
    print('Configured the private authenticated study agent; refresh this binding when the learner session expires.')


if __name__ == '__main__':
    main()
