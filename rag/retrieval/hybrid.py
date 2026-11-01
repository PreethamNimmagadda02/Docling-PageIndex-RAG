"""Hybrid search: top-50 by vector distance + top-50 by keyword rank, fused with RRF (spec SQL),
with an optional doc_id filter ($3)."""
from __future__ import annotations

from dataclasses import dataclass

import config
from ingest.chunk_embed import embed_query
from rag.db import connect

HYBRID_SQL = """
WITH v AS (
  SELECT chunk_id, row_number() OVER (ORDER BY embedding <=> %(emb)s) AS r
  FROM chunks WHERE (%(docs)s::text[] IS NULL OR doc_id = ANY(%(docs)s::text[]))
  ORDER BY embedding <=> %(emb)s LIMIT %(k)s
), k AS (
  SELECT c.chunk_id, row_number() OVER (ORDER BY ts_rank(c.tsv, q) DESC) AS r
  FROM chunks c, websearch_to_tsquery('english', %(q)s) AS q
  WHERE c.tsv @@ q AND (%(docs)s::text[] IS NULL OR c.doc_id = ANY(%(docs)s::text[]))
  ORDER BY ts_rank(c.tsv, q) DESC LIMIT %(k)s
), fused AS (
  SELECT chunk_id, sum(1.0 / (%(rrf)s + r)) AS score
  FROM (SELECT chunk_id, r FROM v UNION ALL SELECT chunk_id, r FROM k) AS u
  GROUP BY chunk_id ORDER BY score DESC LIMIT %(top)s
)
SELECT c.chunk_id, c.doc_id, c.node_id, c.pages, c.text, f.score
FROM fused f JOIN chunks c USING (chunk_id) ORDER BY f.score DESC
"""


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
    import re
    words = [w for w in re.findall(r"[A-Za-z0-9]+", text) if len(w) > 2]
    return " OR ".join(words) if words else text


def hybrid_search(question: str, doc_ids: list[str] | None = None, top: int = config.HYBRID_TOP) -> list[Hit]:
    emb = embed_query(question)
    with connect() as conn:
        rows = conn.execute(HYBRID_SQL, {"emb": emb, "q": _or_query(question), "docs": doc_ids,
                                         "k": config.HYBRID_K, "top": top, "rrf": config.RRF_K}).fetchall()
    return [Hit(*r[:5], float(r[5])) for r in rows]
