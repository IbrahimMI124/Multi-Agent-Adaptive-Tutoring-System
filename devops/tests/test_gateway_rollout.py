"""Keep the gateway's tested graceful rollout safeguards in rendered manifests."""
from pathlib import Path
import shutil
import subprocess

import pytest


def test_gateway_retains_healthy_replicas_and_drains_connections():
    kubectl = shutil.which('kubectl')
    if not kubectl:
        pytest.skip('kubectl is required')
    base = Path(__file__).resolve().parents[1] / 'k8s/base'
    rendered = subprocess.run([kubectl, 'kustomize', str(base)], capture_output=True,
                              text=True, timeout=30, check=True).stdout
    docs = rendered.split('\n---\n')
    deployment = [d for d in docs if d.startswith('apiVersion: apps/v1\nkind: Deployment\n') and '\n  name: gateway\n' in d]
    autoscaler = [d for d in docs if 'kind: HorizontalPodAutoscaler' in d and '\n  name: gateway\n' in d]
    assert len(deployment) == len(autoscaler) == 1
    assert '\n  replicas: 2\n' in deployment[0]
    assert 'maxUnavailable: 0' in deployment[0]
    assert 'preStop:' in deployment[0] and '- sleep 5' in deployment[0]
    assert 'minReplicas: 2' in autoscaler[0]


def test_gateway_forwards_the_browser_host_including_its_port():
    config = Path(__file__).resolve().parents[1] / 'k8s/base/nginx.conf'
    assert 'proxy_set_header Host $http_host;' in config.read_text()
