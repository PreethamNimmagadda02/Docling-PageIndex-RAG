"""Run as: PYTHONPATH=. uv run python scripts/dump_text.py

Write plain page text for each parsed filing to data/text/{doc_id}.txt ('=== page N ===' markers)."""
import re
import sys

from docling_core.types.doc import DoclingDocument

import config
from ingest.adapter import docling_to_pageindex
from ingest.corpus import DOC_IDS

out_dir = config.DATA / "text"
out_dir.mkdir(exist_ok=True)
for d in sys.argv[1:] or DOC_IDS:
    p = config.PARSED_DIR / f"{d}.json"
    if not p.exists():
        continue
    r = docling_to_pageindex(DoclingDocument.load_from_json(p))
    with (out_dir / f"{d}.txt").open("w") as f:
        for pg in r["pages"]:
            f.write(f"\n=== page {pg['page_index']} ===\n" + re.sub(r"</?block[^>]*>", "", pg["markdown"]) + "\n")
    print(d)
