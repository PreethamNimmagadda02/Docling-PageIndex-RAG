"""Document selection: one Haiku call picks the filing(s) a question names from a catalog of titles and
descriptions (written at ingestion). Search and tree search are then scoped to those filings.
Falls back to corpus-wide search when nothing matches or the selector is unsure."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

import config
from rag import llm
from rag.db import connect

SELECT_PROMPT = """Which filing(s) does this question need? Reply with JSON only:
{{"doc_ids": ["<doc id>", ...], "confidence": 0 to 1}}

Rules:
- Match the company AND the filing the question points to: form type (10-K annual report, 10-Q quarterly
  report, 8-K current report, earnings release) and fiscal period.
- Usually one filing. Add a second or third only if the question needs figures from more than one filing.
- If no filing is from the company the question asks about, return an empty list.

Filings (doc id: title - description):
{catalog}

Question: {question}"""


@dataclass
class Selection:
    doc_ids: list[str] = field(default_factory=list)
    confidence: float = 0.0


def corpus_docs() -> list[str] | None:
    """Documents in scope (RAG_CORPUS=core|fresh|all); None means every loaded corpus document (user uploads excluded)."""
    from ingest.corpus import DOC_IDS, FRESH_DOC_IDS
    return {"core": list(DOC_IDS), "fresh": list(DOC_IDS) + list(FRESH_DOC_IDS)}.get(config.CORPUS)


@lru_cache(maxsize=4)
def load_catalog(scope: tuple[str, ...] | None = None) -> dict[str, tuple[str, str]]:
    with connect() as conn:
        rows = conn.execute("SELECT doc_id, title, coalesce(description, '') FROM documents ORDER BY doc_id").fetchall()
    return {d: (t, desc) for d, t, desc in rows
            if (d in scope if scope is not None else not d.startswith(config.UPLOAD_PREFIX))}


async def select_docs(question: str, catalog: dict[str, tuple[str, str]] | None = None) -> Selection:
    if catalog is None:
        scope = corpus_docs()
        catalog = load_catalog(tuple(scope) if scope else None)
    lines = "\n".join(f"- {d}: {t} - {' '.join(desc.split()[:45])}" for d, (t, desc) in catalog.items())
    r = await llm.acomplete([{"role": "user", "content": SELECT_PROMPT.format(catalog=lines, question=question)}],
                            model=config.FAST_MODEL, max_tokens=150, thinking="disabled", tag="doc_select")
    try:
        j = llm.parse_json(r.text)
        ids = [d for d in (j.get("doc_ids") or []) if d in catalog][: config.SHORTLIST_DOCS]
        conf = float(j.get("confidence", 0.0))
    except (ValueError, TypeError, AttributeError):
        ids, conf = [], 0.0
    if conf < config.DOC_SELECT_MIN_CONFIDENCE:
        ids = []
    return Selection(doc_ids=list(dict.fromkeys(ids)), confidence=conf)
