#!/usr/bin/env bash
# Download and parse a held-out filing group (resumable): FRESH_DOC_IDS (default) or V3_DOC_IDS. Run from the project root.
G=${1:-FRESH_DOC_IDS}
set -uo pipefail
for d in $(uv run python -c "from ingest.corpus import $G as g; print(' '.join(g))" 2>/dev/null); do
  [ -s "data/pdfs/$d.pdf" ] || curl -sSfL --retry 5 --retry-all-errors --connect-timeout 30 -m 900 \
    -o "data/pdfs/$d.pdf" "https://raw.githubusercontent.com/patronus-ai/financebench/main/pdfs/$d.pdf" || echo "FAIL download $d"
done
uv run python -c "
from ingest.parse import parse_all
from ingest.corpus import $G as g
parse_all(g)"
