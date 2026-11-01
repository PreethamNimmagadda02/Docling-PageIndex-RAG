#!/usr/bin/env bash
# Download and parse the fresh held-out filings (resumable). Run from the project root.
set -uo pipefail
for d in $(uv run python -c "from ingest.corpus import FRESH_DOC_IDS; print(' '.join(FRESH_DOC_IDS))" 2>/dev/null); do
  [ -s "data/pdfs/$d.pdf" ] || curl -sSfL --retry 5 --retry-all-errors --connect-timeout 30 -m 900 \
    -o "data/pdfs/$d.pdf" "https://raw.githubusercontent.com/patronus-ai/financebench/main/pdfs/$d.pdf" || echo "FAIL download $d"
done
uv run python -c "
from ingest.parse import parse_all
from ingest.corpus import FRESH_DOC_IDS
parse_all(FRESH_DOC_IDS)"
