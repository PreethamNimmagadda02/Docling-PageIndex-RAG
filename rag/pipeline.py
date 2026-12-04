"""One interface for every system: answer(question, history, doc_filter, system, library) -> AnswerResult.

A  vector only   fast path for every question
B  tree only     deep path for every question
C  routed        Haiku router + evidence gate
"""
from __future__ import annotations

import asyncio
import threading
import time
from functools import lru_cache
from itertools import zip_longest

import config
from rag import llm
from rag.db import connect
from rag.generate.answer import generate, rewrite
from rag.generate.assemble import assemble, hits_to_evidence, neighbour_evidence
from rag.generate.citations import check_citations
from rag.profiles import GENERAL, Profile, profile_for
from rag.retrieval.doc_select import corpus_docs, library_docs, select_docs
from rag.retrieval.hybrid import hybrid_search
from rag.retrieval.shortlist import shortlist
from rag.retrieval.statements import statement_evidence
from rag.routing.base import DocHit
from rag.routing.haiku_router import HaikuGate, HaikuRouter
from rag.tree.agent import summarize_steps, tree_search
from rag.types import AnswerResult, Evidence

SYSTEMS = ("A", "B", "C")
_model_lock = threading.Lock()  # embedding / reranker models are shared across threads


@lru_cache(maxsize=1)
def _doc_meta() -> dict[str, DocHit]:
    with connect() as conn:
        rows = conn.execute("SELECT doc_id, title, num_pages FROM documents").fetchall()
    return {d: DocHit(doc_id=d, title=t, pages=n or 0) for d, t, n in rows}


def doc_meta(need: list[str] | tuple = ()) -> dict[str, DocHit]:
    """Document metadata, cached; reloaded once when a named document is missing (a PDF uploaded since)."""
    meta = _doc_meta()
    if any(d not in meta for d in need):
        _doc_meta.cache_clear()
        meta = _doc_meta()
    return meta


def _search(q: str, docs: list[str] | None):
    with _model_lock:
        return hybrid_search(q, docs)


def _rerank(q: str, hits: list):
    if not config.RERANK:
        return hits[:config.RERANK_TOP]
    from rag.retrieval.rerank import rerank
    with _model_lock:
        return rerank(q, hits)


def warm_up() -> None:
    """Load the embedding and rerank models and run each once (which also prepares the GPU), so the first question after
    a start does not wait for them. The API runs it in the background when it starts; a question that comes meanwhile
    waits for the lock instead of loading a second copy."""
    from ingest.chunk_embed import embed_query
    with _model_lock:
        embed_query("warm up")
    if config.RERANK:
        from rag.retrieval.rerank import _model
        with _model_lock:
            _model().predict([("warm up", "warm up")], show_progress_bar=False)


def interleave(lists: list[list]) -> list:
    """Round-robin across documents so one document cannot use up the context budget."""
    return [x for row in zip_longest(*lists) for x in row if x is not None]


def hint_pages(hits: list, doc_id: str, n: int = 6) -> list[int]:
    return list(dict.fromkeys(p for h in hits if h.doc_id == doc_id for p in h.pages))[:n]


async def deep_path(q: str, hits: list, history, doc_filter, trace: dict, profile: Profile) -> list[Evidence]:
    ranked = shortlist(hits)
    if doc_filter:  # a document the user (or the document selector) picked skips the shortlist step
        hint_map = dict(ranked)
        ranked = [(d, hint_map.get(d, [])) for d in doc_filter[:config.SHORTLIST_DOCS]]
    docs = [d for d, _ in ranked]
    outcomes = await asyncio.gather(*(tree_search(d, q, history=history, hints=h, hint_pages=hint_pages(hits, d),
                                                  allowed=set(docs))
                                      for d, h in ranked), return_exceptions=True)
    for o in outcomes:  # spend-cap / missing-key errors must still stop the run
        if isinstance(o, (llm.SpendCapExceeded, llm.LLMUnavailable)):
            raise o
    results = [o for o in outcomes if not isinstance(o, BaseException)]
    errors = {d: f"{type(o).__name__}: {o}" for (d, _), o in zip(ranked, outcomes) if isinstance(o, BaseException)}
    trace["shortlist"] = docs
    trace["tree"] = summarize_steps(results)
    if errors:
        trace["tree_errors"] = errors
    tree_ev = interleave([r.evidence for r in results])  # shortlist order, round-robin
    return tree_ev + (await asyncio.to_thread(statement_evidence, docs) if profile.statements and config.STATEMENTS else [])


async def answer(question: str, history: list[dict] | None = None, doc_filter: list[str] | None = None,
                 system: str = "C", on_event=None, library: bool = False) -> AnswerResult:
    """library applies when nothing is pinned: False searches the evaluation filings exactly as v1 to v3 were
    evaluated (the eval scripts use it); True searches every document, uploads included (the app uses it)."""
    if system not in SYSTEMS:
        raise ValueError(f"system must be one of {SYSTEMS}")
    emit = on_event or (lambda kind, payload: None)
    t0 = time.time()
    usage = llm.new_usage_scope()
    trace: dict = {}

    q = await rewrite(question, history)
    trace["standalone_question"] = q
    pinned = doc_filter or None
    if not pinned and config.DOC_SELECT:
        sel = await (select_docs(q, library=True) if library else select_docs(q))
        trace["doc_select"] = {"doc_ids": sel.doc_ids, "confidence": sel.confidence}
        pinned = sel.doc_ids or None
    router = HaikuRouter()
    route_task = None
    if system == "C" and pinned:  # the document is known: route concurrently with the search
        meta = doc_meta(pinned)
        route_task = asyncio.create_task(router.route(q, [meta[d] for d in pinned if d in meta]))
    hits = await asyncio.to_thread(_search, q, pinned or (library_docs() if library else corpus_docs()))
    trace["hits"] = [(h.doc_id, h.pages, h.node_id, round(h.score, 4)) for h in hits]
    # The filings keep their evaluated wording; any other document gets the general one. When nothing was pinned or
    # picked in the library, the documents the search found decide.
    if pinned or not library:
        profile = profile_for(pinned)
    else:
        found = [d for d, _ in shortlist(hits)]
        profile = profile_for(found) if found else GENERAL

    if system == "A":
        path = "fast"
    elif system == "B":
        path = "deep"
    else:
        near = [d for d, _ in shortlist(hits, n=5)]
        meta = doc_meta(near)   # reloads once if one of them was uploaded since
        doc_hits = [meta[d] for d in near if d in meta]
        if route_task is None:
            route_task = asyncio.create_task(router.route(q, doc_hits))
        decision = await route_task
        path = decision.path
        trace["route"] = {"kind": decision.kind, "confidence": decision.confidence, **decision.signals}
    emit("route", path)

    evidence: list[Evidence] = []
    if path == "fast":
        top = await asyncio.to_thread(_rerank, q, hits)
        evidence = await asyncio.to_thread(hits_to_evidence, top)
        if system == "C":
            g = await HaikuGate().enough(q, [h.text for h in top])  # the reranked chunks themselves
            trace["gate"] = {"enough": g.enough, "score": g.score}
            if not g.enough:
                path = "fast->deep"
                emit("route", path)
    if path != "fast":
        if system == "C":
            # The routed system keeps the reranked chunks as backup evidence behind the tree agent's pages
            # (reranking runs while the agents work, so it adds no latency).
            chunk_task = None if evidence else asyncio.create_task(asyncio.to_thread(
                lambda: hits_to_evidence(_rerank(q, hits))))
            tree_ev = await deep_path(q, hits, history, pinned, trace, profile)
            chunk_ev = evidence if evidence else (await chunk_task if chunk_task else [])
            evidence = tree_ev + chunk_ev
        else:
            evidence = await deep_path(q, hits, history, pinned, trace, profile)
            if not evidence and trace.get("tree_errors"):   # every agent failed: report that, not a misleading "the document does not say"
                raise RuntimeError(f"tree search failed: {next(iter(trace['tree_errors'].values()))}")

    if system == "C" and config.NEIGHBOUR_PAGES:   # lowest priority: only fills budget the ranked evidence left over
        evidence = evidence + await asyncio.to_thread(neighbour_evidence, evidence)
    budget = config.CONTEXT_TOKEN_BUDGET + (config.STATEMENTS_BUDGET if any(e.source == "statements" for e in evidence) else 0)
    context, included = await asyncio.to_thread(assemble, evidence, budget)
    r = await generate(q, context, profile, on_text=lambda t: emit("token", t))
    trace["answer_stop_reason"] = r.stop_reason  # "max_tokens" = truncated answer
    cites = await asyncio.to_thread(check_citations, r.text, included)
    retrieved = list(dict.fromkeys((e.doc_id, e.page) for e in evidence))
    res = AnswerResult(question=question, answer=r.text, citations=cites, retrieved_pages=retrieved, path=path,
                       system=system, cost=usage["cost"], input_tokens=usage["input_tokens"],
                       output_tokens=usage["output_tokens"], latency=time.time() - t0,
                       trace={**trace, "llm": {k: usage[k] for k in ("calls", "cached_calls", "by_tag")}},
                       evidence=evidence)
    emit("done", res)
    return res
