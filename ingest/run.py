"""Ingest parsed filings into Postgres; optionally write Haiku node summaries.

    python -m ingest.run AMD_2022_10K          # adapter -> chunk -> embed -> load
    python -m ingest.run --all                 # every parsed filing in the corpus
    python -m ingest.run --all --summarize     # also Haiku summaries + descriptions (needs API key)
"""
from __future__ import annotations

import argparse
import json
import time

from docling_core.types.doc import DoclingDocument

from ingest.adapter import docling_to_pageindex
from ingest.chunk_embed import chunk_document, embed_passages
from ingest.corpus import DOC_IDS
from ingest.load import load_document
from rag.db import apply_schema
from rag.storage import parsed_key, store


def ingest(doc_id: str, title: str | None = None) -> dict:
    t0 = time.time()
    with store().local_copy(parsed_key(doc_id)) as parsed:
        doc = DoclingDocument.load_from_json(parsed)
    result = docling_to_pageindex(doc)
    chunks = chunk_document(doc, result["item_node"])
    emb = embed_passages([c["text"] for c in chunks])
    stats = load_document(doc_id, result, chunks, emb, num_pages=doc.num_pages(), title=title)
    stats.update(quality=result["quality"], seconds=round(time.time() - t0, 1))
    return stats


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("doc_ids", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--summarize", action="store_true")
    ap.add_argument("--skip-load", action="store_true")
    a = ap.parse_args()
    apply_schema()
    ids = DOC_IDS if a.all else a.doc_ids
    ids = [d for d in ids if store().exists(parsed_key(d))]
    for d in ids:
        if not a.skip_load:
            print(json.dumps(ingest(d)), flush=True)
    if a.summarize:
        import asyncio
        from ingest.summarize import summarize_doc
        for d in ids:
            print(json.dumps(asyncio.run(summarize_doc(d))), flush=True)
