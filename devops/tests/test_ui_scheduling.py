"""The demo's process-local scheduler must be paired with one UI replica."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

DEVOPS = Path(__file__).resolve().parents[1]


def test_compose_ui_declares_single_process_scheduler():
    docker = shutil.which('docker')
    if not docker:
        pytest.skip('Docker Compose is required')
    env = {**os.environ, 'LEARNER_ACCOUNTS_FILE': '/tmp/synthetic-accounts.json'}
    result = subprocess.run([docker, 'compose', '-f', str(DEVOPS / 'compose.yaml'),
                             '--profile', 'ui', 'config', '--format', 'json'],
                            env=env, capture_output=True, text=True, timeout=30, check=True)
    services = json.loads(result.stdout)['services']
    assert services['librechat']['environment']['SCHEDULES_SINGLE_PROCESS'] == 'true'
    assert services['librechat'].get('deploy', {}).get('replicas', 1) == 1


def test_kubernetes_ui_declares_single_replica_and_scheduler():
    kubectl = shutil.which('kubectl')
    if not kubectl:
        pytest.skip('kubectl is required')
    result = subprocess.run([kubectl, 'kustomize', str(DEVOPS / 'k8s/ui')],
                            capture_output=True, text=True, timeout=30, check=True)
    docs = result.stdout.split('\n---\n')
    ui = [doc for doc in docs if 'kind: Deployment' in doc and '\n  name: librechat\n' in doc]
    assert len(ui) == 1
    assert '\n  replicas: 1\n' in ui[0]
    assert 'name: SCHEDULES_SINGLE_PROCESS\n' in ui[0]
    assert 'value: "true"' in ui[0]
