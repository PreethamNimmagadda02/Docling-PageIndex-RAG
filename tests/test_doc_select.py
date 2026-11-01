import asyncio
import json

import pytest

from rag import llm
from tests.fakes import _reply


@pytest.fixture(autouse=True)
def isolated_llm(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "CALL_LOG", tmp_path / "calls.jsonl")
    monkeypatch.setattr(llm, "CACHE", tmp_path / "cache")
    yield
    llm.set_backend(None)


CATALOG = {"AMD_2022_10K": ("AMD 2022 10-K", "AMD annual report FY2022"),
           "BOEING_2022_10K": ("Boeing 2022 10-K", "Boeing annual report FY2022"),
           "VERIZON_2022_10K": ("Verizon 2022 10-K", "Verizon annual report FY2022")}


def test_selector_returns_known_docs_only_and_in_order():
    from rag.retrieval.doc_select import select_docs
    seen = []
    llm.set_backend(lambda req: seen.append(req) or _reply(json.dumps(
        {"doc_ids": ["BOEING_2022_10K", "NOT_A_DOC", "AMD_2022_10K"], "confidence": 0.9})))
    sel = asyncio.run(select_docs("Boeing vs AMD revenue 2022?", catalog=CATALOG))
    assert sel.doc_ids == ["BOEING_2022_10K", "AMD_2022_10K"] and sel.confidence == 0.9
    prompt = seen[0]["messages"][0]["content"]
    assert "AMD_2022_10K: AMD 2022 10-K" in prompt and "Boeing annual report FY2022" in prompt


@pytest.mark.parametrize("reply", ["no json here", json.dumps({"doc_ids": [], "confidence": 0.9}),
                                   json.dumps({"doc_ids": ["AMD_2022_10K"], "confidence": 0.2})])
def test_selector_falls_back_to_corpus_wide(reply):
    from rag.retrieval.doc_select import select_docs
    llm.set_backend(lambda req: _reply(reply))
    assert asyncio.run(select_docs("q", catalog=CATALOG)).doc_ids == []


@pytest.mark.db
def test_pipeline_uses_selected_docs_for_search_and_shortlist(monkeypatch):
    from rag import pipeline
    from rag.retrieval.doc_select import Selection
    from tests.fakes import fake_claude

    async def fake_select(q, catalog=None):
        return Selection(doc_ids=["AMD_2022_10K"], confidence=0.95)

    monkeypatch.setattr(pipeline, "select_docs", fake_select)
    monkeypatch.setattr(pipeline.config, "DOC_SELECT", True)
    llm.set_backend(fake_claude())
    r = asyncio.run(pipeline.answer("What was AMD's total net revenue in 2022?", system="B"))
    assert r.trace["doc_select"]["doc_ids"] == ["AMD_2022_10K"]
    assert r.trace["shortlist"] == ["AMD_2022_10K"]
    assert {d for d, *_ in r.trace["hits"]} == {"AMD_2022_10K"}


@pytest.mark.db
def test_system_c_deep_path_merges_reranked_chunks_after_tree_evidence(monkeypatch):
    from rag import pipeline
    from tests.fakes import fake_claude
    llm.set_backend(fake_claude(route_kind="analysis"))
    r = asyncio.run(pipeline.answer("What was AMD's total net revenue in 2022?", system="C", doc_filter=["AMD_2022_10K"]))
    assert r.path == "deep"
    sources = [e.source for e in r.evidence]
    assert sources[0] == "tree" and "chunk" in sources
    assert sources.index("chunk") > max(i for i, s in enumerate(sources) if s == "tree")


@pytest.mark.db
def test_system_b_stays_tree_only(monkeypatch):
    from rag import pipeline
    from tests.fakes import fake_claude
    llm.set_backend(fake_claude())
    r = asyncio.run(pipeline.answer("What was AMD's total net revenue in 2022?", system="B", doc_filter=["AMD_2022_10K"]))
    assert {e.source for e in r.evidence} == {"tree"}
