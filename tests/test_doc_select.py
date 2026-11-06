import asyncio
import json

import pytest

import config
from ingest.corpus import CORPUS_IDS, DOC_IDS, FRESH_DOC_IDS, V3_DOC_IDS
from rag import llm
from tests.fakes import _reply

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



def test_the_corpus_is_the_84_evaluation_filings():
    assert len(CORPUS_IDS) == 84 == len(set(CORPUS_IDS))
    assert CORPUS_IDS == DOC_IDS + FRESH_DOC_IDS + V3_DOC_IDS


@pytest.mark.parametrize("setting,expected", [("core", DOC_IDS), ("fresh", DOC_IDS + FRESH_DOC_IDS),
                                              ("all", CORPUS_IDS), ("anything else", CORPUS_IDS)])
def test_corpus_docs_is_always_a_list_of_filings(monkeypatch, setting, expected):
    from rag.retrieval.doc_select import corpus_docs
    monkeypatch.setattr(config, "CORPUS", setting)
    docs = corpus_docs()
    assert isinstance(docs, list) and docs == expected and set(docs) <= set(CORPUS_IDS)


def test_the_selector_reads_the_catalog_of_the_corpus_only(monkeypatch):
    from rag.retrieval import doc_select
    scopes = []
    monkeypatch.setattr(doc_select, "load_catalog", lambda scope: scopes.append(scope) or CATALOG)
    monkeypatch.setattr(config, "CORPUS", "all")
    llm.set_backend(lambda req: _reply(json.dumps({"doc_ids": ["AMD_2022_10K"], "confidence": 0.9})))
    assert asyncio.run(doc_select.select_docs("AMD revenue?")).doc_ids == ["AMD_2022_10K"]
    assert scopes == [tuple(CORPUS_IDS)]


def test_the_library_selector_reads_every_document_with_the_general_prompt(monkeypatch):
    from rag.retrieval import doc_select
    scopes, seen = [], []
    monkeypatch.setattr(doc_select, "library_docs", lambda: ["AMD_2022_10K", "Annual_report"])
    monkeypatch.setattr(doc_select, "load_catalog", lambda scope: scopes.append(scope) or CATALOG)
    llm.set_backend(lambda req: seen.append(req) or _reply(json.dumps({"doc_ids": ["AMD_2022_10K"], "confidence": 0.9})))
    assert asyncio.run(doc_select.select_docs("AMD revenue?", library=True)).doc_ids == ["AMD_2022_10K"]
    assert scopes == [("AMD_2022_10K", "Annual_report")]
    prompt = seen[0]["messages"][0]["content"]
    assert prompt.startswith("Which document(s) does this question need?") and "Documents (doc id" in prompt
    assert "10-K annual report" in prompt   # filings are still matched by company, form and period


def test_the_catalog_scope_must_be_a_tuple():
    from rag.retrieval.doc_select import load_catalog
    with pytest.raises(TypeError):
        load_catalog(["AMD_2022_10K"])  # type: ignore[arg-type]   (a list cannot be a cache key)


@pytest.mark.db
def test_the_catalog_holds_the_documents_of_its_scope_only(scratch_docs):
    from rag.retrieval.doc_select import corpus_docs, load_catalog
    doc = scratch_docs.add("Annual report of a test company")
    load_catalog.cache_clear()
    try:
        corpus = load_catalog(tuple(corpus_docs()))
        assert doc not in corpus and set(corpus) <= set(CORPUS_IDS) and corpus["AMD_2022_10K"][0] == "AMD 2022 10-K"
        assert load_catalog((doc,)) == {doc: ("Annual report of a test company", "About Annual report of a test company")}
        assert set(load_catalog((doc, "AMD_2022_10K"))) == {doc, "AMD_2022_10K"}
    finally:
        load_catalog.cache_clear()
