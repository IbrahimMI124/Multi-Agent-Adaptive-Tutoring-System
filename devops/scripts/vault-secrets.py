#!/usr/bin/env python3
"""Copy a KV v2 secret into namespaced Kubernetes Secrets without logging values."""
import base64
import json
import os
import subprocess
import sys
from urllib.request import Request, urlopen

namespace = sys.argv[1]
address = os.environ['VAULT_ADDR'].rstrip('/')
token = os.environ['VAULT_TOKEN']
path = os.environ.get('VAULT_SECRET_PATH') or 'secret/data/spe-devops'
if not token or not path.startswith('secret/data/'):
    raise SystemExit('Expected a Vault token and KV v2 path under secret/data/')
request = Request(f'{address}/v1/{path}', headers={'X-Vault-Token': token})
with urlopen(request, timeout=15) as response:
    data = json.load(response)['data']['data']
accounts = data['learner_accounts_json']
parsed_accounts = json.loads(accounts)
if not isinstance(parsed_accounts, dict) or not parsed_accounts or any(not isinstance(k, str) or not k or not isinstance(v, str) or not v for k, v in parsed_accounts.items()):
    raise SystemExit('learner_accounts_json must map nonempty usernames to nonempty passwords')
settings = data.get('worker_settings_json', '{}')
settings = json.loads(settings)
if not isinstance(settings, dict) or any(not isinstance(v, str) for v in settings.values()):
    raise SystemExit('worker_settings_json must be an object of strings')
secrets = [('learner-accounts', {'learner-accounts.json': accounts})]
if 'worker_settings_json' in data:
    secrets.append(('worker-settings', settings))
for name, values in secrets:
    manifest = {'apiVersion': 'v1', 'kind': 'Secret', 'metadata': {'name': name, 'namespace': namespace},
                'type': 'Opaque', 'data': {k: base64.b64encode(v.encode()).decode() for k, v in values.items()}}
    subprocess.run(['kubectl', 'apply', '-f', '-'], input=json.dumps(manifest), text=True, check=True, stdout=subprocess.DEVNULL)
