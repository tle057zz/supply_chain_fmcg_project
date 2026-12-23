#!/usr/bin/env bash
# Day 10.4 — start the API on port 8001 and the web app on port 3001.
# Uses pipelines/ingestion/.db_env and frontend/.env.local. Does not start the scheduler.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

API_PORT=8001
WEB_PORT=3001
API_HOST=127.0.0.1
DB_ENV="$ROOT/pipelines/ingestion/.db_env"
FRONTEND_ENV="$ROOT/frontend/.env.local"
CHECK_ONLY=0

usage() {
  cat <<'EOF'
Start SupplyChainIQ locally.

  ./scripts/start_local.sh
  ./scripts/start_local.sh --check

The API listens on http://127.0.0.1:8001
The web app listens on http://127.0.0.1:3001
Ctrl+C stops both.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check)
      CHECK_ONLY=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

need_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing command: $1" >&2
    exit 1
  fi
}

env_value() {
  local file="$1"
  local key="$2"
  local line
  line="$(grep -E "^${key}=" "$file" | tail -n 1 || true)"
  if [[ -z "$line" ]]; then
    echo ""
    return
  fi
  printf '%s\n' "${line#*=}"
}

port_busy() {
  local port="$1"
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1
    return
  fi
  python3 - "$port" <<'PY'
import socket
import sys
port = int(sys.argv[1])
sock = socket.socket()
sock.settimeout(0.3)
try:
    sock.connect(("127.0.0.1", port))
except OSError:
    raise SystemExit(1)
else:
    raise SystemExit(0)
finally:
    sock.close()
PY
}

need_cmd python3
need_cmd npm
need_cmd curl

if [[ ! -f "$DB_ENV" ]]; then
  echo "Missing $DB_ENV" >&2
  echo "Copy Render credentials into pipelines/ingestion/.db_env (gitignored)." >&2
  exit 1
fi

if [[ ! -f "$FRONTEND_ENV" ]]; then
  echo "Missing $FRONTEND_ENV" >&2
  echo "Copy frontend/.env.example to frontend/.env.local and keep the token in sync with the API." >&2
  exit 1
fi

API_URL="$(env_value "$FRONTEND_ENV" SUPPLYCHAIN_API_URL)"
API_TOKEN="$(env_value "$FRONTEND_ENV" SUPPLYCHAIN_API_TOKEN)"
if [[ -z "$API_URL" || -z "$API_TOKEN" ]]; then
  echo "frontend/.env.local needs SUPPLYCHAIN_API_URL and SUPPLYCHAIN_API_TOKEN." >&2
  exit 1
fi

if [[ ! -d "$ROOT/frontend/node_modules" ]]; then
  echo "Missing frontend/node_modules. Run: cd frontend && npm install" >&2
  exit 1
fi

if ! python3 -c "import fastapi, uvicorn, psycopg2, pandas" >/dev/null 2>&1; then
  echo "Missing Python packages. Run: python3 -m pip install -r backend/requirements.txt" >&2
  exit 1
fi

if [[ "$CHECK_ONLY" -eq 1 ]]; then
  echo "check=ok"
  echo "api=http://${API_HOST}:${API_PORT}"
  echo "web=http://${API_HOST}:${WEB_PORT}"
  echo "api_url=${API_URL}"
  exit 0
fi

if port_busy "$API_PORT"; then
  echo "Port ${API_PORT} is already in use. Stop that process, then rerun." >&2
  exit 1
fi
if port_busy "$WEB_PORT"; then
  echo "Port ${WEB_PORT} is already in use. Stop that process, then rerun." >&2
  exit 1
fi

API_PID=""
WEB_PID=""

kill_tree() {
  local pid="$1"
  local child
  if [[ -z "$pid" ]]; then
    return
  fi
  for child in $(pgrep -P "$pid" || true); do
    kill_tree "$child"
  done
  kill "$pid" >/dev/null 2>&1 || true
}

cleanup() {
  kill_tree "$WEB_PID"
  kill_tree "$API_PID"
  wait >/dev/null 2>&1 || true
}

trap cleanup EXIT INT TERM

echo "Starting API on http://${API_HOST}:${API_PORT}"
SUPPLYCHAIN_API_TOKEN="$API_TOKEN" python3 -m uvicorn backend.app.main:app \
  --host "$API_HOST" --port "$API_PORT" &
API_PID=$!

for _ in $(seq 1 50); do
  if curl -sf --max-time 8 "http://${API_HOST}:${API_PORT}/health" >/dev/null; then
    break
  fi
  if ! kill -0 "$API_PID" >/dev/null 2>&1; then
    echo "API exited before becoming healthy." >&2
    exit 1
  fi
  sleep 0.2
done
if ! curl -sf --max-time 8 "http://${API_HOST}:${API_PORT}/health" >/dev/null; then
  echo "API did not become healthy on port ${API_PORT}." >&2
  exit 1
fi

echo "Starting web app on http://${API_HOST}:${WEB_PORT}"
(
  cd "$ROOT/frontend"
  npm run dev -- --port "$WEB_PORT"
) &
WEB_PID=$!

for _ in $(seq 1 80); do
  if port_busy "$WEB_PORT"; then
    break
  fi
  if ! kill -0 "$WEB_PID" >/dev/null 2>&1; then
    echo "Web app exited before becoming ready." >&2
    exit 1
  fi
  sleep 0.25
done
if ! port_busy "$WEB_PORT"; then
  echo "Web app did not become ready on port ${WEB_PORT}." >&2
  exit 1
fi

echo "API  http://${API_HOST}:${API_PORT}/health"
echo "Web  http://${API_HOST}:${WEB_PORT}/"
echo "Ctrl+C stops both."

wait "$API_PID" "$WEB_PID"
