"""One interface for every system: answer(question, history, doc_filter, system) -> AnswerResult.

A  vector only   fast path for every question
B  tree only     deep path for every question
C  routed        Haiku router + evidence gate
D  routed        Jev router + Jev gate (only when the SDK and key are available)
"""
from __future__ import annotations

import asyncio
import threading
import time
from functools import lru_cache

import config
from rag import llm
from rag.db import connect
from rag.generate.answer import generate, rewrite
from rag.generate.assemble import assemble, hits_to_evidence
from rag.generate.citations import check_citations
from rag.retrieval.hybrid import hybrid_search
from rag.retrieval.shortlist import shortlist
from rag.routing.base import DocHit, make_gate, make_router
from rag.tree.agent import summarize_steps, tree_search
from rag.types import AnswerResult, Evidence

SYSTEMS = ("A", "B", "C", "D")
_model_lock = threading.Lock()  # embedding / reranker models are shared across threads


@lru_cache(maxsize=1)
def doc_meta() -> dict[str, DocHit]:
    from ingest.load import doc_title
    with connect() as conn:
        rows = conn.execute("SELECT doc_id, title, num_pages FROM documents").fetchall()
    return {d: DocHit(doc_id=d, title=t, doc_type=doc_title(d)[1], pages=n or 0) for d, t, n in rows}


def _search(q: str, docs: list[str] | None):
    with _model_lock:
        return hybrid_search(q, docs)


def _rerank(q: str, hits: list):
    if not config.RERANK:
        return hits[:config.RERANK_TOP]
    from rag.retrieval.rerank import rerank
    with _model_lock:
        return rerank(q, hits)


async def deep_path(q: str, hits: list, history, doc_filter, trace: dict) -> list[Evidence]:
    ranked = shortlist(hits)
    if doc_filter:  # a document the user picked skips the shortlist step
        hint_map = dict(ranked)
        ranked = [(d, hint_map.get(d, [])) for d in doc_filter[:config.SHORTLIST_DOCS]]
    docs = [d for d, _ in ranked]
    results = await asyncio.gather(*(tree_search(d, q, history=history, hints=h, allowed=set(docs))
                                     for d, h in ranked))
    trace["shortlist"] = docs
    trace["tree"] = summarize_steps(results)
    return [e for r in results for e in r.evidence]  # documents in shortlist order


async def answer(question: str, history: list[dict] | None = None, doc_filter: list[str] | None = None,
                 system: str = "C", on_event=None) -> AnswerResult:
    if system not in SYSTEMS:
        raise ValueError(f"system must be one of {SYSTEMS}")
    emit = on_event or (lambda kind, payload: None)
    t0 = time.time()
    usage = llm.new_usage_scope()
    trace: dict = {}

    q, _ = await rewrite(question, history)
    trace["standalone_question"] = q
    hits = await asyncio.to_thread(_search, q, doc_filter)
    trace["hits"] = [(h.doc_id, h.pages, h.node_id, round(h.score, 4)) for h in hits]

    if system == "A":
        path = "fast"
    elif system == "B":
        path = "deep"
    else:
        meta = doc_meta()
        doc_hits = [meta[d] for d, _ in shortlist(hits, n=5) if d in meta]
        decision = await make_router("jev" if system == "D" else "haiku").route(q, doc_hits)
        path = decision.path
        trace["route"] = {"kind": decision.kind, "confidence": decision.confidence, **decision.signals}
    emit("route", path)

    evidence: list[Evidence] = []
    if path == "fast":
        top = await asyncio.to_thread(_rerank, q, hits)
        evidence = await asyncio.to_thread(hits_to_evidence, top)
        if system in ("C", "D"):
            g = await make_gate("jev" if system == "D" else "haiku").enough(q, [e.text for e in evidence])
            trace["gate"] = {"enough": g.enough, "score": g.score}
            if not g.enough:
                path = "fast->deep"
                emit("route", path)
    if path != "fast":
        evidence = await deep_path(q, hits, history, doc_filter, trace)

    context, included = await asyncio.to_thread(assemble, evidence)
    r = await generate(q, context, on_text=lambda t: emit("token", t))
    cites = await asyncio.to_thread(check_citations, r.text, included)
    retrieved = list(dict.fromkeys((e.doc_id, p) for e in evidence for p in (e.pages or [e.page])))
    res = AnswerResult(question=question, answer=r.text, citations=cites, retrieved_pages=retrieved, path=path,
                       system=system, cost=usage["cost"], input_tokens=usage["input_tokens"],
                       output_tokens=usage["output_tokens"], latency=time.time() - t0,
                       trace={**trace, "llm": {k: usage[k] for k in ("calls", "cached_calls", "by_tag")}},
                       evidence=evidence)
    emit("done", res)
    return res
