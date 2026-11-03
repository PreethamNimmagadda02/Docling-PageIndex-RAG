"""Hybrid search: top-50 by vector distance + top-50 by keyword rank, fused with RRF (spec SQL),
with an optional doc_id filter. No filter = every corpus document (user uploads are only searched when named)."""
from __future__ import annotations

import re
from dataclasses import dataclass

import config
from ingest.chunk_embed import embed_query
from rag.db import connect

HYBRID_SQL = """
WITH v AS (
  SELECT chunk_id, row_number() OVER (ORDER BY embedding <=> %(emb)s, chunk_id) AS r
  FROM chunks WHERE ((%(docs)s::text[] IS NULL AND doc_id NOT LIKE '{upload}') OR doc_id = ANY(%(docs)s::text[]))
  ORDER BY embedding <=> %(emb)s, chunk_id LIMIT %(k)s
), k AS (
  SELECT c.chunk_id, row_number() OVER (ORDER BY ts_rank(c.tsv, q) DESC, c.chunk_id) AS r
  FROM chunks c, websearch_to_tsquery('english', %(q)s) AS q
  WHERE c.tsv @@ q AND ((%(docs)s::text[] IS NULL AND c.doc_id NOT LIKE '{upload}') OR c.doc_id = ANY(%(docs)s::text[]))
  ORDER BY ts_rank(c.tsv, q) DESC, c.chunk_id LIMIT %(k)s
), fused AS (
  SELECT chunk_id, sum(1.0 / (%(rrf)s + r)) AS score
  FROM (SELECT chunk_id, r FROM v UNION ALL SELECT chunk_id, r FROM k) AS u
  GROUP BY chunk_id ORDER BY score DESC, chunk_id LIMIT %(top)s
)
SELECT c.chunk_id, c.doc_id, c.node_id, c.pages, c.text, f.score
FROM fused f JOIN chunks c USING (chunk_id) ORDER BY f.score DESC, c.chunk_id
""".replace("{upload}", config.UPLOAD_LIKE.replace("%", "%%"))  # %% = a literal % in a psycopg query


@dataclass
class Hit:
    chunk_id: int
    doc_id: str
    node_id: str | None
    pages: list[int]
    text: str
    score: float


def _or_query(text: str) -> str:
    """Keyword arm: OR the content words so long questions still match (plainto_tsquery ANDs
    every word, which almost never matches a 512-token chunk for a 30-word question)."""
    words = [w for w in re.findall(r"[A-Za-z0-9]+", text) if len(w) > 2 or any(ch.isdigit() for ch in w)]
    return " OR ".join(words) if words else text


def prepare(conn) -> None:
    """HNSW returns at most ef_search rows (pgvector default 40); the vector arm needs HYBRID_K."""
    conn.execute(f"SET hnsw.ef_search = {max(100, 2 * config.HYBRID_K)}")


def hybrid_search(question: str, doc_ids: list[str] | None = None, top: int = config.HYBRID_TOP) -> list[Hit]:
    emb = embed_query(question)
    with connect() as conn:
        prepare(conn)
        rows = conn.execute(HYBRID_SQL, {"emb": emb, "q": _or_query(question), "docs": doc_ids,
                                         "k": config.HYBRID_K, "top": top, "rrf": config.RRF_K}).fetchall()
    return [Hit(r[0], r[1], r[2], r[3], r[4], float(r[5])) for r in rows]
