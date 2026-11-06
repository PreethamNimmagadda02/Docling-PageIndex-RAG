"""The pipeline with a scripted Claude: systems A, B, C end to end on the real database, and its helpers."""
import asyncio
import json
from unittest.mock import MagicMock

import pytest

import config
from rag import llm
from tests.fakes import agent_backend, fake_claude


def _need_amd():
    from rag.db import connect
    try:
        with connect() as c:
            row = c.execute("SELECT count(*) FROM chunks WHERE doc_id='AMD_2022_10K' AND refs IS NOT NULL").fetchone()
            n = row[0] if row else 0
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"database unavailable: {e}")
    if not n:
        pytest.skip("AMD_2022_10K not loaded with chunk refs")


def run(system, **kw):
    from rag.pipeline import answer
    return asyncio.run(answer("What was AMD's total net revenue in 2022?", system=system,
                              doc_filter=["AMD_2022_10K"], **kw))


@pytest.mark.db
def test_system_a_fast_path_cites_retrieved_block():
    _need_amd()
    llm.set_backend(fake_claude())
    r = run("A")
    assert r.path == "fast" and r.retrieved_pages
    assert r.citations and all(c.in_context for c in r.citations)
    assert r.citations[0].bbox is not None and r.citations[0].block_text


@pytest.mark.db
def test_system_b_tree_path_reads_pages():
    _need_amd()
    seen, fake = [], fake_claude()
    llm.set_backend(lambda req: seen.append(req) or fake(req))
    r = run("B")
    assert r.path == "deep" and {e.source for e in r.evidence} <= {"tree", "statements"} and r.evidence[0].source == "tree"
    assert all(q.get("betas") for q in seen if q.get("tools"))  # agent drops mismatched thinking blocks
    assert ("AMD_2022_10K", 54) in r.retrieved_pages
    assert r.trace["tree"][0]["pages_read"] == [54]
    assert r.citations and r.citations[0].in_context


@pytest.mark.db
def test_system_c_gate_escalates_to_deep():
    _need_amd()
    llm.set_backend(fake_claude(route_kind="lookup", gate_enough=False))
    r = run("C")
    assert r.path == "fast->deep"
    assert r.trace["gate"]["enough"] is False


@pytest.mark.db
def test_system_c_routes_analysis_on_long_doc_to_deep():
    _need_amd()
    llm.set_backend(fake_claude(route_kind="analysis"))
    r = run("C")
    assert r.path == "deep" and r.trace["route"]["kind"] == "analysis"
    sources = [e.source for e in r.evidence]  # tree evidence first, reranked chunks as backup after it
    assert sources[0] == "tree" and sources.index("chunk") > max(i for i, s in enumerate(sources) if s == "tree")


@pytest.mark.db
def test_follow_up_is_rewritten_and_cost_tracked():
    _need_amd()
    llm.set_backend(fake_claude())
    from rag.pipeline import answer
    hist = [{"role": "user", "content": "Tell me about AMD"}, {"role": "assistant", "content": "AMD makes chips."}]
    r = asyncio.run(answer("and its revenue?", history=hist, system="A", doc_filter=["AMD_2022_10K"]))
    assert r.trace["standalone_question"] == "What was AMD's revenue in 2022?"
    assert r.cost > 0 and r.trace["llm"]["calls"] >= 2


# ---- the tree-search agent: odd final replies, and no fallback to another document ------------------------------

@pytest.mark.db
def test_agent_survives_non_list_evidence():
    from rag.tree.agent import tree_search
    llm.set_backend(agent_backend(json.dumps({"evidence": "No relevant passage found", "missing": "all"})))
    r = asyncio.run(tree_search("AMD_2022_10K", "q"))
    assert r.evidence == []


@pytest.mark.db
def test_agent_explicit_empty_evidence_adds_no_pages():
    from rag.tree.agent import tree_search
    llm.set_backend(agent_backend(json.dumps({"evidence": [], "missing": "not in this filing"})))
    r = asyncio.run(tree_search("AMD_2022_10K", "q"))
    assert r.pages_read == [54] and r.evidence == []


@pytest.mark.db
def test_agent_unparseable_reply_falls_back_to_pages_read():
    from rag.tree.agent import tree_search
    llm.set_backend(agent_backend("I could not format JSON, sorry"))
    r = asyncio.run(tree_search("AMD_2022_10K", "q"))
    assert [e.page for e in r.evidence] == [54]


# ---- pipeline helpers ---------------------------------------------------------------------------------------------

def test_interleave_documents_round_robin():
    from rag.pipeline import interleave
    assert interleave([["a1", "a2", "a3"], ["b1"], ["c1", "c2"]]) == ["a1", "b1", "c1", "a2", "c2", "a3"]


@pytest.mark.db
def test_deep_path_survives_one_failing_agent(monkeypatch):
    from rag import pipeline
    from rag.profiles import FILINGS
    from rag.retrieval.hybrid import Hit
    from rag.tree.agent import TreeResult

    async def fake_tree_search(doc_id, q, **kw):
        if doc_id == "BOEING_2022_10K":
            raise RuntimeError("agent blew up")
        return TreeResult(doc_id=doc_id, evidence=[], pages_read=[], calls=0)

    monkeypatch.setattr(pipeline, "tree_search", fake_tree_search)
    hits = [Hit(1, "AMD_2022_10K", None, [1], "t", 0.03), Hit(2, "BOEING_2022_10K", None, [1], "t", 0.02)]
    trace = {}
    ev = asyncio.run(pipeline.deep_path("q", hits, None, None, trace, FILINGS))
    assert not [e for e in ev if e.source == "tree"] and "agent blew up" in json.dumps(trace["tree_errors"])


# system C routes with the router and gate it is built from
@pytest.mark.db
def test_system_b_reports_a_failed_tree_search_instead_of_an_empty_answer(monkeypatch):
    """When every tree agent fails (a rate limit, say) and nothing else was found, the answer must not say the document
    lacks the information: it is an error the user can retry."""
    from rag import pipeline

    async def all_agents_failed(q, hits, history, doc_filter, trace, profile):
        trace["tree_errors"] = {"Annual_report": "RateLimitError: slow down"}
        return []

    monkeypatch.setattr(pipeline, "_search", lambda q, docs: [])
    monkeypatch.setattr(pipeline, "deep_path", all_agents_failed)
    with pytest.raises(RuntimeError, match="tree search failed: RateLimitError"):
        asyncio.run(pipeline.answer("What is the notice period?", doc_filter=["Annual_report"], system="B"))


def test_a_question_searches_the_filings_unless_documents_are_pinned(monkeypatch):
    """Nothing pinned: the evaluation filings only. Pinned: exactly the pinned documents, an uploaded one included."""
    from ingest.corpus import CORPUS_IDS
    from rag import pipeline

    searched = []
    monkeypatch.setattr(pipeline, "_search", lambda q, docs: searched.append(docs) or [])
    monkeypatch.setattr(config, "DOC_SELECT", False)
    monkeypatch.setattr(config, "CORPUS", "all")
    llm.set_backend(fake_claude())
    asyncio.run(pipeline.answer("What was AMD's revenue?", system="A"))
    asyncio.run(pipeline.answer("What is the notice period?", system="A", doc_filter=["Annual_report"]))
    asyncio.run(pipeline.answer("Compare them", system="A", doc_filter=["Annual_report", "AMD_2022_10K"]))
    assert searched == [list(CORPUS_IDS), ["Annual_report"], ["Annual_report", "AMD_2022_10K"]]


@pytest.mark.parametrize("found,profile", [(["AMD_2022_10K"], "FILINGS"), (["AMD_2022_10K", "Annual_report"], "GENERAL"),
                                           ([], "GENERAL")])
def test_in_the_library_scope_nothing_pinned_searches_every_document(monkeypatch, found, profile):
    """The app's scope: with nothing pinned, the library selector is asked and every document, uploads included, is
    searched; the documents found decide the wording (the filings' only when all of them are filings). The default
    scope is still the evaluated one."""
    from ingest.corpus import CORPUS_IDS
    from rag import pipeline, profiles
    from rag.retrieval.doc_select import Selection

    searched, asked, used = [], [], []
    monkeypatch.setattr(pipeline, "_search", lambda q, docs: searched.append(docs) or [])
    monkeypatch.setattr(pipeline, "library_docs", lambda: ["AMD_2022_10K", "Annual_report"])
    monkeypatch.setattr(pipeline, "shortlist", lambda hits, n=None: [(d, []) for d in found])

    async def select(q, catalog=None, library=False):
        asked.append(library)
        return Selection()
    real_generate = pipeline.generate

    async def generate(q, context, prof, on_text=None):
        used.append(prof)
        return await real_generate(q, context, prof, on_text=on_text)
    monkeypatch.setattr(pipeline, "select_docs", select)
    monkeypatch.setattr(pipeline, "generate", generate)
    monkeypatch.setattr(config, "DOC_SELECT", True)
    monkeypatch.setattr(config, "CORPUS", "all")
    llm.set_backend(fake_claude())
    asyncio.run(pipeline.answer("What is the notice period?", system="A", library=True))
    asyncio.run(pipeline.answer("What was AMD's revenue?", system="A"))
    assert searched == [["AMD_2022_10K", "Annual_report"], list(CORPUS_IDS)] and asked == [True, False]
    assert used == [getattr(profiles, profile), profiles.FILINGS]


def test_system_c_uses_the_router_and_gate(monkeypatch):
    from rag import pipeline
    from rag.routing.base import GateDecision, RouteDecision
    seen = []

    class R:
        async def route(self, q, hits):
            seen.append("router")
            return RouteDecision(path="fast", kind="lookup", confidence=0.9)

    class G:
        async def enough(self, q, passages):
            seen.append(("passages", len(passages)))
            return GateDecision(enough=True, score=0.9)

    monkeypatch.setattr(pipeline, "HaikuRouter", R)
    monkeypatch.setattr(pipeline, "HaikuGate", G)
    llm.set_backend(fake_claude())
    asyncio.run(pipeline.answer("What was AMD's total net revenue in 2022?", system="C", doc_filter=["AMD_2022_10K"]))
    assert "router" in seen
    # the gate sees the same reranked chunks (8), not per-page fragments
    assert ("passages", config.RERANK_TOP) in seen


def test_pipeline_reloads_doc_metadata_when_a_named_document_is_new(monkeypatch):
    from rag import pipeline
    from rag.routing.base import DocHit

    old = {"A": DocHit("A", "A", 5)}
    new = old | {"Annual_report": DocHit("Annual_report", "t", 9)}

    meta = MagicMock(side_effect=lambda: new if meta.cache_clear.called else old)   # the cached loader: fresh after cache_clear()
    monkeypatch.setattr(pipeline, "_doc_meta", meta)
    assert pipeline.doc_meta() is old and meta.cache_clear.call_count == 0           # nothing named: cached copy
    assert pipeline.doc_meta(["A"]) is old and meta.cache_clear.call_count == 0      # known document: cached copy
    assert "Annual_report" in pipeline.doc_meta(["Annual_report"]) and meta.cache_clear.call_count == 1
