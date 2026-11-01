#!/usr/bin/env bash
# One-command demo: database, API and UI. Ctrl-C stops the API and UI (the database keeps running).
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose up -d db
until docker exec ragproject-db pg_isready -U rag -q; do sleep 1; done
uv run uvicorn api.main:app --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT
until curl -s localhost:8000/health >/dev/null; do sleep 1; done
RAG_API=http://127.0.0.1:8000 uv run streamlit run ui/app.py --server.headless true
