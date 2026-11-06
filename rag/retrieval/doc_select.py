"""Document selection: one Haiku call picks the document(s) a question names from a catalog of titles and
descriptions (written at ingestion). Search and tree search are then scoped to them; a pinned document needs no
selection. Falls back to searching the whole scope when nothing matches or the selector is unsure.

Two scopes. The evaluated one is the SEC-filing corpus, with SELECT_PROMPT written for filings (unchanged, so the
published results still apply). The app's is the whole library, uploads included, with LIBRARY_SELECT_PROMPT, which
works for any kind of document and keeps the filing rules as one case of it."""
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

LIBRARY_SELECT_PROMPT = """Which document(s) does this question need? Reply with JSON only:
{{"doc_ids": ["<doc id>", ...], "confidence": 0 to 1}}

Rules:
- Match what the question points to: its subject, the organisation, person or work it names, the kind of document,
  and the period, version or edition. For a company filing, match the company, the form type (10-K annual report,
  10-Q quarterly report, 8-K current report, earnings release) and the fiscal period.
- Usually one document. Add a second or third only if the question needs more than one.
- If no document is about what the question asks, return an empty list.

Documents (doc id: title - description):
{catalog}

Question: {question}"""


@dataclass
class Selection:
    doc_ids: list[str] = field(default_factory=list)
    confidence: float = 0.0


def corpus_docs() -> list[str]:
    """Documents in scope when nothing is pinned (RAG_CORPUS=core|fresh|all): the evaluation filings."""
    from ingest.corpus import CORPUS_IDS, DOC_IDS, FRESH_DOC_IDS
    return {"core": DOC_IDS, "fresh": DOC_IDS + FRESH_DOC_IDS}.get(config.CORPUS, CORPUS_IDS)


def library_docs() -> list[str]:
    """Every document, uploads included: what a question with nothing pinned searches in the app (answer(..., library=True))."""
    with connect() as conn:
        return [d for (d,) in conn.execute("SELECT doc_id FROM documents ORDER BY doc_id").fetchall()]


@lru_cache(maxsize=4)
def load_catalog(scope: tuple[str, ...]) -> dict[str, tuple[str, str]]:
    with connect() as conn:
        rows = conn.execute("SELECT doc_id, title, coalesce(description, '') FROM documents ORDER BY doc_id").fetchall()
    return {d: (t, desc) for d, t, desc in rows if d in scope}


async def select_docs(question: str, catalog: dict[str, tuple[str, str]] | None = None,
                      library: bool = False) -> Selection:
    """library=False: the evaluated selector over the filings. library=True: any document in the library."""
    if catalog is None:
        catalog = load_catalog(tuple(library_docs() if library else corpus_docs()))
    lines = "\n".join(f"- {d}: {t} - {' '.join(desc.split()[:45])}" for d, (t, desc) in catalog.items())
    prompt = LIBRARY_SELECT_PROMPT if library else SELECT_PROMPT
    r = await llm.acomplete([{"role": "user", "content": prompt.format(catalog=lines, question=question)}],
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
