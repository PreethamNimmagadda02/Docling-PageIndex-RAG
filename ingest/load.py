"""Load one document into Postgres: one transaction per document, delete-then-insert."""
from __future__ import annotations

import json
import re

import numpy as np
from psycopg.types.json import Jsonb

import config
from rag.db import connect

FORMS = [("EARNINGS", "Earnings release"), ("10K", "10-K"), ("10Q", "10-Q"), ("8K", "8-K")]


def doc_title(doc_id: str) -> tuple[str, str]:
    """('AMD 2022 10-K', '10-K') from 'AMD_2022_10K'; ('Pfizer 2023Q2 10-Q', '10-Q') from 'Pfizer_2023Q2_10Q'."""
    from ingest.corpus import COMPANY

    form = next((label for key, label in FORMS if key in doc_id.upper()), "Filing")
    m = re.match(r"^(.*?)_(\d{4}(?:Q\d)?)_", doc_id)
    raw, period = (m.group(1), m.group(2)) if m else (doc_id, "")
    company = COMPANY.get(raw, raw.replace("_", " ").title())
    dated = re.search(r"dated-(\d{4}-\d{2}-\d{2})", doc_id)
    return f"{company} {period} {form}{f' ({dated.group(1)})' if dated else ''}".strip(), form


def load_document(doc_id: str, result: dict, chunks: list[dict], embeddings: np.ndarray,
                  num_pages: int, description: str | None = None) -> dict:
    title, _ = doc_title(doc_id)
    with connect() as conn, conn.cursor() as cur:
        for table in ("chunks", "blocks", "pages"):
            cur.execute(f"DELETE FROM {table} WHERE doc_id = %s", (doc_id,))
        cur.execute("DELETE FROM documents WHERE doc_id = %s", (doc_id,))
        cur.execute(
            "INSERT INTO documents (doc_id, title, s3_key, num_pages, description, tree) VALUES (%s,%s,%s,%s,%s,%s)",
            (doc_id, title, f"pdfs/{doc_id}.pdf", num_pages, description, Jsonb(result["structure"])))
        cur.executemany(
            "INSERT INTO pages (doc_id, page_no, markdown, image_key) VALUES (%s,%s,%s,%s)",
            [(doc_id, p["page_index"], p["markdown"],
              f"pages/{doc_id}/{p['page_index']}.png"
              if (config.PAGES_DIR / doc_id / f"{p['page_index']}.png").exists() else None)
             for p in result["pages"]])
        seen = set()
        rows = []
        for b in result["blocks"]:
            if b["ref"] not in seen:
                seen.add(b["ref"])
                rows.append((doc_id, b["ref"], b["page_no"], b["bbox"]))
        cur.executemany("INSERT INTO blocks (doc_id, ref, page_no, bbox) VALUES (%s,%s,%s,%s)", rows)
        cur.executemany(
            "INSERT INTO chunks (doc_id, node_id, pages, refs, text, embedding) VALUES (%s,%s,%s,%s,%s,%s)",
            [(doc_id, c["node_id"], c["pages"], c.get("refs"), c["text"], e) for c, e in zip(chunks, embeddings)])
        conn.commit()
    return {"doc_id": doc_id, "title": title, "pages": len(result["pages"]),
            "blocks": len(rows), "chunks": len(chunks)}


def update_tree(doc_id: str, structure: list, description: str | None) -> None:
    with connect() as conn:
        conn.execute("UPDATE documents SET tree = %s, description = COALESCE(%s, description) WHERE doc_id = %s",
                     (Jsonb(structure), description, doc_id))
        conn.commit()


def load_tree(doc_id: str) -> list:
    with connect() as conn:
        row = conn.execute("SELECT tree FROM documents WHERE doc_id = %s", (doc_id,)).fetchone()
    if row is None:
        raise KeyError(doc_id)
    return row[0] if not isinstance(row[0], str) else json.loads(row[0])
