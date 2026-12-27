#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [[ ! -f .env.example ]]; then
  echo "setup.sh: .env.example not found" >&2
  exit 1
fi

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "copied .env.example to .env"
else
  echo ".env already exists; leaving it unchanged"
fi

set -a
# shellcheck disable=SC1091
source .env
set +a

API_PORT="${KEYCHEST_API_PORT:-8080}"
API_URL="http://127.0.0.1:${API_PORT}"
CLI_CONFIG_DIR="${HOME}/.keychest"
CLI_CONFIG="${CLI_CONFIG_DIR}/.env"

if [[ ! -d "$CLI_CONFIG_DIR" ]]; then
  mkdir -p "$CLI_CONFIG_DIR"
  echo "created ${CLI_CONFIG_DIR}"
fi

if [[ ! -f "$CLI_CONFIG" ]]; then
  if [[ ! -f examples/keychest.env ]]; then
    echo "setup.sh: examples/keychest.env not found" >&2
    exit 1
  fi
  sed "s|host.docker.internal:[0-9][0-9]*|host.docker.internal:${API_PORT}|g" \
    examples/keychest.env > "$CLI_CONFIG"
  echo "copied examples/keychest.env to ${CLI_CONFIG}"
else
  echo "${CLI_CONFIG} already exists; leaving it unchanged"
fi

make build
make api-up

echo "waiting for API at ${API_URL}/version"
for _ in $(seq 1 40); do
  if curl -sf "${API_URL}/version" >/dev/null; then
    break
  fi
  sleep 0.5
done

if ! curl -sf "${API_URL}/version" >/dev/null; then
  echo "setup.sh: API did not become ready at ${API_URL}" >&2
  exit 1
fi

if [[ -f data/master.key ]]; then
  echo "master key already exists at data/master.key; skipping /setup generate"
  exit 0
fi

python3 - "$API_URL" <<'PY'
import json
import secrets
import string
import sys
import urllib.error
import urllib.request

api_url = sys.argv[1].rstrip("/")
upper = string.ascii_uppercase
lower = string.ascii_lowercase
digits = string.digits
special = "!@#$%^&*()-_=+,.<>?/[]{};:"
alphabet = upper + lower + digits + special

chars = (
    [secrets.choice(upper) for _ in range(3)]
    + [secrets.choice(lower) for _ in range(3)]
    + [secrets.choice(digits) for _ in range(3)]
    + [secrets.choice(special) for _ in range(3)]
)
chars.extend(secrets.choice(alphabet) for _ in range(8))
for index in range(len(chars) - 1, 0, -1):
    swap_with = secrets.randbelow(index + 1)
    chars[index], chars[swap_with] = chars[swap_with], chars[index]
password = "".join(chars)

body = json.dumps({"master_password": password}).encode("utf-8")
request = urllib.request.Request(
    f"{api_url}/setup",
    data=body,
    headers={
        "Accept": "application/json",
        "Content-Type": "application/json",
    },
    method="POST",
)

try:
    with urllib.request.urlopen(request, timeout=10) as response:
        payload = json.loads(response.read().decode("utf-8"))
        status_code = response.status
except urllib.error.HTTPError as exc:
    detail = exc.read().decode("utf-8", errors="replace")
    print(f"setup.sh: /setup failed ({exc.code}): {detail}", file=sys.stderr)
    raise SystemExit(1) from exc
except urllib.error.URLError as exc:
    print(f"setup.sh: could not reach API at {api_url}: {exc.reason}", file=sys.stderr)
    raise SystemExit(1) from exc

if status_code != 201 or payload.get("status") != "created":
    print(f"setup.sh: unexpected /setup response: HTTP {status_code} {payload}", file=sys.stderr)
    raise SystemExit(1)

print("created")
print(password)
PY
