#!/usr/bin/env bash
# The whole stack with one command: Docker -> Postgres + MinIO + Redis -> API (:8077), which also serves the web app
# (ui/web) at http://localhost:8077. Safe to run again: whatever is already up is reused. Ctrl-C stops the API it started;
# the containers keep running (docker compose stop to stop them).
set -euo pipefail
cd "$(dirname "$0")/.."
API_PORT=${API_PORT:-8077}
api_up() { curl -sf "localhost:$API_PORT/health" >/dev/null; }
app_up() { curl -sf "localhost:$API_PORT/" | grep -q 'id="composer"'; }   # the web app's chat box, whatever its name

[ -f .env ] || { cp .env.example .env; echo "Created .env from .env.example: set ANTHROPIC_API_KEY for live answers."; }

if ! docker info >/dev/null 2>&1; then
  echo "Starting Docker Desktop..."
  open -a Docker 2>/dev/null || { echo "Docker is not running and could not be started." >&2; exit 1; }
  until docker info >/dev/null 2>&1; do sleep 2; done
fi
docker compose up -d db minio redis
until docker exec docling-pageindex-rag-db pg_isready -U rag -q; do sleep 1; done
until curl -sf localhost:9100/minio/health/live >/dev/null; do sleep 1; done

if ! api_up; then
  uv run uvicorn api.main:app --port "$API_PORT" &
  API_PID=$!
  trap 'kill $API_PID 2>/dev/null' EXIT
  until api_up; do
    kill -0 "$API_PID" 2>/dev/null || { echo "The API did not start (see the log above)." >&2; exit 1; }
    sleep 1
  done
fi

if ! app_up; then
  echo "An older API is running on port $API_PORT without the web app: stop it (Ctrl-C in its terminal) and run this again." >&2
  exit 1
fi
echo "Ready: app http://localhost:$API_PORT | API docs http://localhost:$API_PORT/docs | MinIO console http://localhost:9101"
if [ -n "${API_PID:-}" ]; then wait "$API_PID"; fi
