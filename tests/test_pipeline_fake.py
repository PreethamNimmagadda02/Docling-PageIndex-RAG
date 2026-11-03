"""End-to-end plumbing of systems A, B, C on the real database with a scripted Claude."""
import asyncio

import pytest

from rag import llm
from tests.fakes import fake_claude

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("isolated_llm")]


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


def test_system_a_fast_path_cites_retrieved_block():
    _need_amd()
    llm.set_backend(fake_claude())
    r = run("A")
    assert r.path == "fast" and r.retrieved_pages
    assert r.citations and all(c.in_context for c in r.citations)
    assert r.citations[0].bbox is not None and r.citations[0].block_text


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


def test_system_c_gate_escalates_to_deep():
    _need_amd()
    llm.set_backend(fake_claude(route_kind="lookup", gate_enough=False))
    r = run("C")
    assert r.path == "fast->deep"
    assert r.trace["gate"]["enough"] is False


def test_system_c_routes_analysis_on_long_doc_to_deep():
    _need_amd()
    llm.set_backend(fake_claude(route_kind="analysis"))
    r = run("C")
    assert r.path == "deep" and r.trace["route"]["kind"] == "analysis"
    sources = [e.source for e in r.evidence]  # tree evidence first, reranked chunks as backup after it
    assert sources[0] == "tree" and sources.index("chunk") > max(i for i, s in enumerate(sources) if s == "tree")


def test_follow_up_is_rewritten_and_cost_tracked():
    _need_amd()
    llm.set_backend(fake_claude())
    from rag.pipeline import answer
    hist = [{"role": "user", "content": "Tell me about AMD"}, {"role": "assistant", "content": "AMD makes chips."}]
    r = asyncio.run(answer("and its revenue?", history=hist, system="A", doc_filter=["AMD_2022_10K"]))
    assert r.trace["standalone_question"] == "What was AMD's revenue in 2022?"
    assert r.cost > 0 and r.trace["llm"]["calls"] >= 2
