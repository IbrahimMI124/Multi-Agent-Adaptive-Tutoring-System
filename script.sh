export SPE_LOCAL_DIR="$(mktemp -d /tmp/spe-devops.XXXXXX)"
export LEARNER_ACCOUNTS_FILE="$SPE_LOCAL_DIR/accounts.json"
export LIBRECHAT_ENV_FILE="$SPE_LOCAL_DIR/librechat.env"

python3 - <<'PY'
import json, os, secrets
from pathlib import Path

accounts = Path(os.environ["LEARNER_ACCOUNTS_FILE"])
accounts.write_text(json.dumps({"learner_a": secrets.token_urlsafe(24)}))
accounts.chmod(0o644)  # The container can read this demo file inside the private temp directory.

env = Path(os.environ["LIBRECHAT_ENV_FILE"])
env.write_text(
    f"CREDS_KEY={secrets.token_hex(32)}\n"
    f"CREDS_IV={secrets.token_hex(16)}\n"
    f"JWT_SECRET={secrets.token_hex(32)}\n"
    f"JWT_REFRESH_SECRET={secrets.token_hex(32)}\n"
    "ALLOW_REGISTRATION=true\n"
)
env.chmod(0o600)
PY

docker compose -f devops/compose.yaml --profile ui up -d --build