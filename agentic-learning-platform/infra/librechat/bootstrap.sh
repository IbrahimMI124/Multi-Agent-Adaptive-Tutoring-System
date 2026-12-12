#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
workbench="$project_root/.local/librechat"
release="v0.8.9"

mkdir -p "$project_root/.local/worker-materials"
LEARNER_ACCOUNTS_FILE="$project_root/.local/learner-accounts.json" python - <<'PYCODE'
import json
import os
from pathlib import Path
from secrets import token_urlsafe

file = Path(os.environ["LEARNER_ACCOUNTS_FILE"])
if not file.exists():
    fd = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as output:
        json.dump({name: token_urlsafe(24) for name in ("learner_a", "learner_b")}, output)
PYCODE
if [[ ! -d "$workbench/.git" ]]; then
  git clone --branch "$release" --depth 1 https://github.com/LibreChat-AI/LibreChat.git "$workbench"
fi
cp "$project_root/infra/librechat/docker-compose.override.yml" "$workbench/docker-compose.override.yml"
cp "$project_root/infra/librechat/librechat.yaml" "$workbench/librechat.yaml"
mkdir -p "$workbench"/{data-node,logs,images,uploads,skill}
docker run --rm --user 0 -v "$workbench:/workbench" mongo:8.0.20 \
  chown -R "$(id -u):$(id -g)" \
  /workbench/data-node /workbench/logs /workbench/images /workbench/uploads /workbench/skill
if [[ ! -f "$workbench/.env" ]]; then
  cp "$workbench/.env.example" "$workbench/.env"
  WORKBENCH_ENV="$workbench/.env" python - <<'PY'
import os
import re
import secrets
from pathlib import Path

path = Path(os.environ["WORKBENCH_ENV"])
content = path.read_text()
values = {
    "CREDS_KEY": secrets.token_hex(32),
    "CREDS_IV": secrets.token_hex(16),
    "JWT_SECRET": secrets.token_hex(32),
    "JWT_REFRESH_SECRET": secrets.token_hex(32),
    "MEILI_MASTER_KEY": secrets.token_hex(32),
    "ADMIN_PANEL_SESSION_SECRET": secrets.token_hex(32),
    "APP_TITLE": "Adaptive Tutoring Workbench",
    "OPENAI_API_KEY": "user_provided",
    "ANTHROPIC_API_KEY": "user_provided",
    "BAN_VIOLATIONS": "false",
}
for key, value in values.items():
    content, count = re.subn(rf"^{key}=.*$", f"{key}={value}", content, flags=re.M)
    if count != 1:
        raise SystemExit(f"Could not configure {key}")
content += f"\nUID={os.getuid()}\nGID={os.getgid()}\n"
content += f"CODEX_BRIDGE_KEY={secrets.token_hex(32)}\n"
path.write_text(content)
path.chmod(0o600)
PY
fi

# Keep local provisioning mistakes from locking out the disposable account.
sed -i 's/^BAN_VIOLATIONS=.*/BAN_VIOLATIONS=false/' "$workbench/.env"

if ! grep -q '^CODEX_BRIDGE_KEY=' "$workbench/.env"; then
  WORKBENCH_ENV="$workbench/.env" python - <<'PY'
import os
import secrets
from pathlib import Path
path = Path(os.environ["WORKBENCH_ENV"])
with path.open("a") as out:
    out.write(f"CODEX_BRIDGE_KEY={secrets.token_hex(32)}\n")
PY
fi

install -d -m 700 "$project_root/.local/bridge-socket"
unit_dir="${XDG_DATA_HOME:-$HOME/.local/share}/systemd/user"
unit_name="adaptive-tutoring-codex-bridge.service"
mkdir -p "$unit_dir"
cat > "$unit_dir/$unit_name" <<EOF
[Unit]
Description=Adaptive Tutoring Workbench Codex bridge

[Service]
WorkingDirectory=$project_root
Environment="PATH=$PATH"
Environment=PYTHONPATH=infra/librechat
ExecStartPre=/usr/bin/rm -f .local/bridge-socket/codex.sock
ExecStart="$(command -v uv)" run --no-project --with fastapi --with uvicorn uvicorn codex_adapter:app --uds .local/bridge-socket/codex.sock
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable "$unit_name"
systemctl --user restart "$unit_name"
(cd "$project_root" && curl --fail --silent --show-error --retry 6 --retry-delay 1 --retry-all-errors \
  --unix-socket .local/bridge-socket/codex.sock http://localhost/health >/dev/null)

cd "$workbench"
docker compose config --quiet
docker compose up -d --build
docker compose restart api
curl --fail --silent --show-error --retry 18 --retry-delay 1 --retry-all-errors \
  http://127.0.0.1:3080/api/config >/dev/null
curl --fail --silent --show-error --retry 6 --retry-delay 1 --retry-all-errors \
  http://127.0.0.1:8001/health >/dev/null
printf 'LibreChat: http://localhost:3080\nPrototype API: http://localhost:8000/docs\nAuthenticated learner API: http://localhost:8001/docs\n'
