"""Namespace isolation must apply to both watched logs and Filebeat state."""
from pathlib import Path
import shutil
import subprocess

import pytest


def test_filebeat_uses_its_own_namespace_for_logs_and_registry():
    kubectl = shutil.which('kubectl')
    if not kubectl:
        pytest.skip('kubectl is required')
    base = Path(__file__).resolve().parents[1] / 'k8s/base'
    rendered = subprocess.run([kubectl, 'kustomize', str(base)], capture_output=True,
                              text=True, timeout=30, check=True).stdout
    docs = rendered.split('\n---\n')
    filebeat = [d for d in docs if 'kind: DaemonSet' in d and '\n  name: filebeat\n' in d]
    config = [d for d in docs if 'kind: ConfigMap' in d and 'filebeat.yml:' in d]
    assert len(filebeat) == len(config) == 1
    assert 'name: POD_NAMESPACE' in filebeat[0]
    assert 'fieldPath: metadata.namespace' in filebeat[0]
    assert 'subPathExpr: $(POD_NAMESPACE)' in filebeat[0]
    assert 'learner-api-*_\u0024{POD_NAMESPACE:' in config[0]
    assert 'gateway-*_\u0024{POD_NAMESPACE:' in config[0]
    assert '_spe-devops_' not in config[0]
