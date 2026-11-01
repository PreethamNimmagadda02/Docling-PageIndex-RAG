#!/usr/bin/env bash
# Load a held-out filing group into Postgres and write its Haiku summaries (resumable).
# Usage: scripts/ingest_group.sh V3_DOC_IDS   (run scripts/fetch_fresh.sh V3_DOC_IDS first)
set -uo pipefail
IDS=$(uv run python -c "from ingest.corpus import $1 as g; print(' '.join(g))" 2>/dev/null)
uv run python -m ingest.run $IDS
uv run python -m ingest.run --skip-load --summarize $IDS
