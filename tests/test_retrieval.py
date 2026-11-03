"""Retrieval: reranking, hybrid (vector + keyword) search and the keyword query."""
import types
from contextlib import contextmanager

import pytest

from ingest.corpus import CORPUS_IDS


# rerank must not overwrite the RRF scores the shortlist sums
def test_rerank_does_not_mutate_hits(monkeypatch):
    from rag.retrieval import rerank as rr
    from rag.retrieval.hybrid import Hit

    class FakeCE:
        def predict(self, pairs, **kw):
            return [0.9 - 0.1 * i for i in range(len(pairs))]

    monkeypatch.setattr(rr, "_model", lambda: FakeCE())
    hits = [Hit(i, "D", None, [1], f"t{i}", 0.02) for i in range(5)]
    top = rr.rerank("q", hits, top=3)
    assert [h.score for h in hits] == [0.02] * 5
    assert [h.score for h in top] == pytest.approx([0.9, 0.8, 0.7])


# the vector arm supplies its full k candidates even when the keyword arm matches nothing
@pytest.mark.db
def test_vector_arm_returns_50_candidates():
    from ingest.chunk_embed import embed_query
    from rag.db import connect
    from rag.retrieval.hybrid import HYBRID_SQL, prepare
    with connect() as conn:
        prepare(conn)
        rows = conn.execute(HYBRID_SQL, {"emb": embed_query("revenue"), "q": "zzqxqzz", "docs": list(CORPUS_IDS), "k": 50,
                                         "top": 200, "rrf": 60}).fetchall()
    assert len(rows) == 50


@pytest.mark.db
def test_rrf_ties_broken_by_chunk_id():
    from rag.retrieval.hybrid import hybrid_search
    hits = hybrid_search("total net revenue", top=100)
    for a, b in zip(hits, hits[1:]):
        assert a.score > b.score or (a.score == b.score and a.chunk_id < b.chunk_id)


def test_keyword_query_keeps_short_tokens_with_digits():
    from rag.retrieval.hybrid import _or_query
    q = _or_query("What was 3M's Q2 revenue?")
    assert "3M" in q and "Q2" in q


# ---- the scope of a search: the evaluation filings unless documents are named --------------------------------

def test_hybrid_search_scope_is_always_a_list_of_documents(monkeypatch):
    """No database: the search is given the documents it covers, never NULL (the SQL is just `doc_id = ANY(docs)`)."""
    from rag.retrieval import hybrid

    sent = []

    @contextmanager
    def recording_connect():
        yield types.SimpleNamespace(execute=lambda q, params=None: sent.append(params) or types.SimpleNamespace(fetchall=lambda: []))
    monkeypatch.setattr(hybrid, "connect", recording_connect)
    monkeypatch.setattr(hybrid, "embed_query", lambda q: [0.0])
    for named in (None, [], ["AMD_2022_10K"], ["Annual_report", "AMD_2022_10K"]):
        sent.clear()
        hybrid.hybrid_search("revenue", named)
        assert sent[-1]["docs"] == (named or list(CORPUS_IDS))
    assert "IS NULL" not in hybrid.HYBRID_SQL.upper() and hybrid.HYBRID_SQL.count("doc_id = ANY(%(docs)s::text[])") == 2


@pytest.mark.db
def test_a_document_outside_the_corpus_is_searched_only_when_named(scratch_docs):
    from rag.retrieval.hybrid import hybrid_search

    doc = scratch_docs.add("Turbine report", text="Zanzibar quokka turbine maintenance interval is nine thousand hours.")
    q = "zanzibar quokka turbine maintenance interval"
    assert {h.doc_id for h in hybrid_search(q)} <= set(CORPUS_IDS)                  # nothing pinned: the filings only
    assert doc not in {h.doc_id for h in hybrid_search(q, ["AMD_2022_10K"])}         # another document pinned
    assert [h.doc_id for h in hybrid_search(q, [doc])] == [doc]                      # named: searched, and only it
    assert doc in {h.doc_id for h in hybrid_search(q, [doc, "AMD_2022_10K"])}        # pinned together with a filing
