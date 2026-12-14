"""Exercise both Ansible overlays without contacting or changing a cluster."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

DEVOPS = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("overlay,missing_ui_secret,runtime", [
    ("base", False, "cri"), ("ui", False, "cri"), ("ui", True, "cri"),
    ("base", False, "docker"), ("ui", False, "docker"),
])
def test_playbook_renders_selected_image_and_waits_for_expected_workloads(tmp_path, overlay, missing_ui_secret, runtime):
    ansible = shutil.which("ansible-playbook")
    real_kubectl = shutil.which("kubectl")
    if not ansible or not real_kubectl:
        pytest.skip("Ansible and kubectl are required")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "calls.jsonl"
    kubectl = bin_dir / "kubectl"
    kubectl.write_text(r"""#!/usr/bin/env python3
import json, os, subprocess, sys
args = sys.argv[1:]
body = sys.stdin.read() if args and args[-1] == '-' else ''
with open(os.environ['CALL_LOG'], 'a') as output:
    output.write(json.dumps({'args': args, 'stdin': body}) + '\n')
if args[:1] == ['kustomize']:
    sys.exit(subprocess.call([os.environ['REAL_KUBECTL']] + args))
if args[:2] == ['create', 'namespace']:
    print('apiVersion: v1\nkind: Namespace\nmetadata:\n  name: spe-devops')
elif 'get' in args and 'secret' in args:
    if 'librechat-settings' in args and os.environ.get('MISSING_UI_SECRET') == '1':
        sys.exit(1)
    print('secret/test')
elif 'apply' in args:
    print('resource unchanged')
else:
    print('ok')
""")
    kubectl.chmod(0o755)
    env = dict(os.environ)
    for key in ("VAULT_ADDR", "VAULT_TOKEN", "VAULT_SECRET_PATH"):
        env.pop(key, None)
    env.update(PATH=str(bin_dir) + os.pathsep + env["PATH"], REAL_KUBECTL=real_kubectl,
               CALL_LOG=str(log), MISSING_UI_SECRET="1" if missing_ui_secret else "0", ANSIBLE_LOCAL_TEMP=str(tmp_path / "ansible-local"),
               ANSIBLE_REMOTE_TEMP=str(tmp_path / "ansible-remote"), ANSIBLE_NOCOLOR="1")
    result = subprocess.run([ansible, "-i", str(DEVOPS / "ansible/inventory.ini"),
                             str(DEVOPS / "ansible/site.yml"), "-e",
                             f"app_image=example/spe-app:ci-test deployment_overlay={overlay} deployment_container_runtime={runtime}"],
                            env=env, text=True, capture_output=True, timeout=90)
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    if missing_ui_secret:
        assert result.returncode != 0
        assert not any("kind: Deployment" in call["stdin"] for call in calls)
        return
    assert result.returncode == 0, result.stdout + result.stderr
    rendered = [c["stdin"] for c in calls if "apply" in c["args"] and "kind: Deployment" in c["stdin"]]
    assert len(rendered) == 1
    assert "image: example/spe-app:ci-test" in rendered[0]
    assert "image: spe-app:local" not in rendered[0]
    assert ("mountPath: /var/lib/docker/containers" in rendered[0]) == (runtime == "docker")
    assert ("name: librechat" in rendered[0]) == (overlay == "ui")
    rollout_targets = [arg for c in calls if "rollout" in c["args"] for arg in c["args"] if arg.startswith("deployment/")]
    assert rollout_targets == (["deployment/learner-api", "deployment/gateway", "deployment/librechat"] if overlay == "ui" else ["deployment/learner-api", "deployment/gateway"])
    assert any("librechat-settings" in c["args"] for c in calls) == (overlay == "ui")
