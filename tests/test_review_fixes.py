"""Regression tests for the final review's Important findings (written before the fixes)."""
import asyncio
import json
import threading

import pytest

import config
from rag import llm
from tests.fakes import _reply


@pytest.fixture(autouse=True)
def isolated_llm(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "CALL_LOG", tmp_path / "calls.jsonl")
    monkeypatch.setattr(llm, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(llm, "_spent", None)
    yield
    llm.set_backend(None)


# I1 — rerank must not overwrite the RRF scores the shortlist sums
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


# I2 + I3 — agent output robustness and no wrong-document fallback
def _agent_backend(final_json):
    def fn(req):
        if len(req["messages"]) == 1:
            return _reply("", stop="tool_use", content=[{"type": "tool_use", "id": "t1", "name": "get_page_content",
                                                         "input": {"pages": "54"}}])
        return _reply(final_json)
    return fn


@pytest.mark.db
def test_agent_survives_non_list_evidence():
    from rag.tree.agent import tree_search
    llm.set_backend(_agent_backend(json.dumps({"evidence": "No relevant passage found", "missing": "all"})))
    r = asyncio.run(tree_search("AMD_2022_10K", "q"))
    assert r.evidence == []


@pytest.mark.db
def test_agent_explicit_empty_evidence_adds_no_pages():
    from rag.tree.agent import tree_search
    llm.set_backend(_agent_backend(json.dumps({"evidence": [], "missing": "not in this filing"})))
    r = asyncio.run(tree_search("AMD_2022_10K", "q"))
    assert r.pages_read == [54] and r.evidence == []


@pytest.mark.db
def test_agent_unparseable_reply_falls_back_to_pages_read():
    from rag.tree.agent import tree_search
    llm.set_backend(_agent_backend("I could not format JSON, sorry"))
    r = asyncio.run(tree_search("AMD_2022_10K", "q"))
    assert [e.page for e in r.evidence] == [54]


def test_interleave_documents_round_robin():
    from rag.pipeline import interleave
    assert interleave([["a1", "a2", "a3"], ["b1"], ["c1", "c2"]]) == ["a1", "b1", "c1", "a2", "c2", "a3"]


@pytest.mark.db
def test_deep_path_survives_one_failing_agent(monkeypatch):
    from rag import pipeline
    from rag.retrieval.hybrid import Hit
    from rag.tree.agent import TreeResult

    async def fake_tree_search(doc_id, q, **kw):
        if doc_id == "BOEING_2022_10K":
            raise RuntimeError("agent blew up")
        return TreeResult(doc_id=doc_id, evidence=[], pages_read=[], calls=0)

    monkeypatch.setattr(pipeline, "tree_search", fake_tree_search)
    hits = [Hit(1, "AMD_2022_10K", None, [1], "t", 0.03), Hit(2, "BOEING_2022_10K", None, [1], "t", 0.02)]
    trace = {}
    ev = asyncio.run(pipeline.deep_path("q", hits, None, None, trace))
    assert ev == [] and "agent blew up" in json.dumps(trace["tree_errors"])


# I4 — split frozen across relabels; stale rows dropped; explicit qids
def test_split_frozen_when_a_label_changes(tmp_path, monkeypatch):
    from eval import build_questions as bq
    monkeypatch.setattr(bq, "SPLIT_FILE", tmp_path / "split.json")
    monkeypatch.setattr(bq, "OUT", tmp_path / "q.jsonl")
    monkeypatch.setattr(bq, "REVIEW", tmp_path / "review.csv")
    first = {q["qid"]: q["split"] for q in bq.build()}
    flip = next(k for k, v in bq.DRAFT_LABELS.items() if v == "lookup")
    monkeypatch.setitem(bq.DRAFT_LABELS, flip, "analysis")
    second = {q["qid"]: q["split"] for q in bq.build()}
    assert first == second


def test_mine_questions_require_explicit_qid(tmp_path, monkeypatch):
    from eval import build_questions as bq
    p = tmp_path / "mine.yaml"
    p.write_text("- doc_id: AMD_2022_10K\n  label: lookup\n  question: q\n  answer: a\n  pages: [1]\n")
    monkeypatch.setattr(bq, "MINE", p)
    with pytest.raises(ValueError):
        bq.load_mine()


def test_stats_drops_rows_not_in_the_split(tmp_path, monkeypatch):
    from eval import stats
    from eval.build_questions import load_questions
    tune_q = load_questions("tune")[0]
    report_q = load_questions("report")[0]
    rows = [{"qid": q["qid"], "label": q["label"], "correct": True, "error": None, "cost": 0.0, "latency": 1.0,
             "retrieved_pages": [], "doc_id": q["doc_id"], "gold_pages": q["gold_pages"]} for q in (tune_q, report_q)]
    (tmp_path / "A_report.judged.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    monkeypatch.setattr(stats, "RUNS", tmp_path)
    assert set(stats.load("report")["A"]) == {report_q["qid"]}


# I5 — judge truncation / bad replies are not "incorrect"
@pytest.mark.parametrize("reply,stop", [('{"verdict": "corr', "max_tokens"), ("[1, 2]", "end_turn"), ("no json", "end_turn")])
def test_judge_failure_is_none_not_incorrect(tmp_path, monkeypatch, reply, stop):
    from eval import judge
    from eval.build_questions import load_questions
    q = load_questions("tune")[0]
    run = tmp_path / "A_tune.jsonl"
    run.write_text(json.dumps({"qid": q["qid"], "system": "A", "answer": "x", "error": None}) + "\n")
    llm.set_backend(lambda req: _reply(reply, stop=stop))
    out = asyncio.run(judge.judge_run(run))
    row = json.loads(out.read_text().splitlines()[0])
    assert row["correct"] is None and row["judge_error"]


def test_judge_gets_room_to_think():
    from eval import judge
    seen = []
    llm.set_backend(lambda req: seen.append(req) or _reply('{"verdict": "correct", "reason": "r"}'))
    asyncio.run(judge.grade("q", "gold", "-", "cand"))
    assert seen[0]["max_tokens"] >= 2000


# M1 / M2 / M3 — hybrid search
@pytest.mark.db
def test_vector_arm_returns_50_candidates():
    from ingest.chunk_embed import embed_query
    from rag.db import connect
    from rag.retrieval.hybrid import HYBRID_SQL, prepare
    with connect() as conn:
        prepare(conn)
        rows = conn.execute(HYBRID_SQL, {"emb": embed_query("revenue"), "q": "zzqxqzz", "docs": None, "k": 50,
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


# M6 — cache tmp names unique; a torn log line does not break spend accounting
def test_concurrent_cache_writes_same_key():
    errs = []

    def w():
        try:
            for _ in range(40):
                llm._cache_put("k" * 64, {"content": [], "stop_reason": "end_turn", "usage": {}})
        except Exception as e:  # noqa: BLE001
            errs.append(e)
    ts = [threading.Thread(target=w) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errs


def test_torn_log_line_tolerated():
    llm.CALL_LOG.write_text('{"cost": 0.5, "cached": false}\n{"cost": 0.2, "cach')
    assert llm.spent() == pytest.approx(0.5)


# M7 — uncached runs for latency
def test_cache_read_can_be_disabled(monkeypatch):
    calls = []
    llm.set_backend(lambda req: calls.append(1) or _reply("x"))
    llm.complete([{"role": "user", "content": "same"}])
    monkeypatch.setattr(llm, "CACHE_READ", False)
    r = llm.complete([{"role": "user", "content": "same"}])
    assert len(calls) == 2 and not r.cached


# M9 — citation parsing
def test_range_page_and_reordered_attrs():
    from rag.generate.citations import parse_citations
    a = ("Revenue rose <cite doc=\"AMD_2022_10K\" page=\"41-43\"/>. "
         "Costs fell <cite page='12' block='#/texts/3' doc='BOEING_2022_10K'/>.")
    p = parse_citations(a)
    assert p[0][:3] == ("AMD_2022_10K", 41, None)
    assert p[1][:3] == ("BOEING_2022_10K", 12, "#/texts/3")


# M10 — JSON parsing robustness
def test_parse_json_fence_without_newline():
    assert llm.parse_json('```json{"a": 1}```') == {"a": 1}


# M11 — system C honours ROUTER_BACKEND / GATE_BACKEND
@pytest.mark.db
def test_system_c_uses_configured_backends(monkeypatch):
    from rag import pipeline
    from rag.routing.base import GateDecision, RouteDecision
    from tests.fakes import fake_claude
    seen = []

    class R:
        async def route(self, q, hits):
            return RouteDecision(path="fast", kind="lookup", confidence=0.9)

    class G:
        async def enough(self, q, passages):
            seen.append(("passages", len(passages)))
            return GateDecision(enough=True, score=0.9)

    monkeypatch.setattr(config, "ROUTER_BACKEND", "jev")
    monkeypatch.setattr(config, "GATE_BACKEND", "jev")
    monkeypatch.setattr(pipeline, "make_router", lambda b=None: seen.append(("router", b)) or R())
    monkeypatch.setattr(pipeline, "make_gate", lambda b=None: seen.append(("gate", b)) or G())
    llm.set_backend(fake_claude())
    asyncio.run(pipeline.answer("What was AMD's total net revenue in 2022?", system="C", doc_filter=["AMD_2022_10K"]))
    assert ("router", "jev") in seen and ("gate", "jev") in seen
    # M12 — the gate sees the same reranked chunks (8), not per-page fragments
    assert ("passages", config.RERANK_TOP) in seen


# M13 — run errors count as wrong and are reported
def test_run_errors_count_as_incorrect():
    from eval.stats import summarize
    rows = {"q1": {"qid": "q1", "label": "lookup", "correct": True, "error": None, "cost": 0.01, "latency": 1.0,
                   "retrieved_pages": [], "doc_id": "D", "gold_pages": [1]},
            "q2": {"qid": "q2", "label": "lookup", "correct": None, "error": "RuntimeError: x", "latency": 1.0}}
    r = summarize({"A": rows})[0]
    assert r["acc_all"] == pytest.approx(0.5) and r["errors"] == 1 and r["n"] == 2


def test_judge_handles_fresh_questions(tmp_path):
    from eval import judge
    from eval.build_questions import load_questions
    q = load_questions("fresh")[0]
    run = tmp_path / "A_fresh.jsonl"
    run.write_text(json.dumps({"qid": q["qid"], "system": "A", "answer": "x", "error": None}) + "\n")
    llm.set_backend(lambda req: _reply('{"verdict": "correct", "reason": "r"}'))
    out = asyncio.run(judge.judge_run(run))
    assert len(out.read_text().splitlines()) == 1
