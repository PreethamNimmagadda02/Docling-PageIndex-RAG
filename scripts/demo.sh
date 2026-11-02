#!/usr/bin/env bash
# One-command demo: database, API and UI. Ctrl-C stops the API and UI (the database keeps running).
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose up -d db minio redis   # Postgres + MinIO (PDFs, parsed JSON, page images) + Redis (reply cache)
until docker exec docling-pageindex-rag-db pg_isready -U rag -q; do sleep 1; done
until curl -s localhost:9100/minio/health/live >/dev/null; do sleep 1; done
uv run uvicorn api.main:app --port 8077 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT
until curl -s localhost:8077/health >/dev/null; do sleep 1; done
RAG_API=http://127.0.0.1:8077 uv run streamlit run ui/app.py --server.headless true
