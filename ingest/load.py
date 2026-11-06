"""Load one document into Postgres: one transaction per document, delete-then-insert."""
from __future__ import annotations

import re

import numpy as np
from psycopg import sql
from psycopg.types.json import Jsonb

from ingest.corpus import COMPANY, CORPUS_IDS
from rag.db import connect
from rag.storage import page_key, pages_prefix, store

FORMS = [("EARNINGS", "Earnings release"), ("10K", "10-K"), ("10Q", "10-Q"), ("8K", "8-K")]


def doc_title(doc_id: str) -> str:
    """'AMD 2022 10-K' from 'AMD_2022_10K'; 'Pfizer 2023Q2 10-Q' from 'Pfizer_2023Q2_10Q'."""
    form = next((label for key, label in FORMS if key in doc_id.upper()), "Filing")
    m = re.match(r"^(.*?)_(\d{4}(?:Q\d)?)_", doc_id)
    raw, period = (m.group(1), m.group(2)) if m else (doc_id, "")
    company = COMPANY.get(raw, raw.replace("_", " ").title())
    dated = re.search(r"dated-(\d{4}-\d{2}-\d{2})", doc_id)
    return f"{company} {period} {form}{f' ({dated.group(1)})' if dated else ''}".strip()


def stored_title(doc_id: str) -> str:
    """The title a document was given when it was uploaded; the evaluation filings derive theirs from the id."""
    if doc_id not in CORPUS_IDS:
        with connect() as conn:
            row = conn.execute("SELECT title FROM documents WHERE doc_id = %s", (doc_id,)).fetchone()
        if row:
            return row[0]
    return doc_title(doc_id)


def load_document(doc_id: str, result: dict, chunks: list[dict], embeddings: np.ndarray,
                  num_pages: int, title: str | None = None) -> dict:
    title = title or doc_title(doc_id)
    images = set(store().list(pages_prefix(doc_id)))  # which pages have an image in storage
    with connect() as conn, conn.cursor() as cur:
        for table in ("chunks", "blocks", "pages"):
            cur.execute(sql.SQL("DELETE FROM {} WHERE doc_id = %s").format(sql.Identifier(table)), (doc_id,))
        kept = cur.execute("DELETE FROM documents WHERE doc_id = %s RETURNING category", (doc_id,)).fetchone()  # re-indexing keeps it
        cur.execute(
            "INSERT INTO documents (doc_id, title, s3_key, num_pages, tree, category) VALUES (%s,%s,%s,%s,%s,%s)",
            (doc_id, title, f"pdfs/{doc_id}.pdf", num_pages, Jsonb(result["structure"]), kept[0] if kept else None))
        cur.executemany(
            "INSERT INTO pages (doc_id, page_no, markdown, image_key) VALUES (%s,%s,%s,%s)",
            [(doc_id, p["page_index"], p["markdown"],
              page_key(doc_id, p["page_index"]) if page_key(doc_id, p["page_index"]) in images else None)
             for p in result["pages"]])
        cur.executemany("INSERT INTO blocks (doc_id, ref, page_no, bbox) VALUES (%s,%s,%s,%s)",
                        [(doc_id, b["ref"], b["page_no"], b["bbox"]) for b in result["blocks"]])
        cur.executemany(
            "INSERT INTO chunks (doc_id, node_id, pages, refs, text, embedding) VALUES (%s,%s,%s,%s,%s,%s)",
            [(doc_id, c["node_id"], c["pages"], c.get("refs"), c["text"], e) for c, e in zip(chunks, embeddings)])
    return {"doc_id": doc_id, "title": title, "pages": len(result["pages"]),
            "blocks": len(result["blocks"]), "chunks": len(chunks)}  # the connection commits on exit


def update_tree(doc_id: str, structure: list, description: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE documents SET tree = %s, description = %s WHERE doc_id = %s",
                     (Jsonb(structure), description, doc_id))


def load_tree(doc_id: str) -> list:
    with connect() as conn:
        row = conn.execute("SELECT tree FROM documents WHERE doc_id = %s", (doc_id,)).fetchone()
    if row is None:
        raise KeyError(doc_id)
    return row[0]  # jsonb arrives as a list
