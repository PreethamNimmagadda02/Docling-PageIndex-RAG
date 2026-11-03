"""Evaluation: question splits, run statistics and the judge."""
import asyncio
import json

import pytest

from eval.stats import page_hit, paired_bootstrap
from rag import llm
from tests.fakes import _reply


def test_paired_bootstrap_identical_is_zero():
    d, (lo, hi) = paired_bootstrap([1, 0, 1, 1], [1, 0, 1, 1])
    assert d == 0 and lo == 0 and hi == 0


def test_paired_bootstrap_interval_contains_diff():
    a = [1] * 30 + [0] * 20
    b = [1] * 25 + [0] * 25
    d, (lo, hi) = paired_bootstrap(a, b)
    assert abs(d - 0.1) < 1e-9 and lo <= d <= hi


def test_page_hit_requires_gold_doc_and_top5():
    row = {"doc_id": "X", "gold_pages": [10], "retrieved_pages": [["Y", 10], ["X", 3], ["X", 4], ["X", 5], ["X", 6], ["X", 10]]}
    assert not page_hit(row)          # X/10 is 6th
    row["retrieved_pages"].insert(0, ["X", 10])
    assert page_hit(row)


# ---- question splits ---------------------------------------------------------------------------------------------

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


# ---- run statistics ----------------------------------------------------------------------------------------------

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


# a run error counts as wrong and is reported
def test_run_errors_count_as_incorrect():
    from eval.stats import summarize
    rows = {"q1": {"qid": "q1", "label": "lookup", "correct": True, "error": None, "cost": 0.01, "latency": 1.0,
                   "retrieved_pages": [], "doc_id": "D", "gold_pages": [1]},
            "q2": {"qid": "q2", "label": "lookup", "correct": None, "error": "RuntimeError: x", "latency": 1.0}}
    r = summarize({"A": rows})[0]
    assert r["acc_all"] == pytest.approx(0.5) and r["errors"] == 1 and r["n"] == 2


# ---- the judge ---------------------------------------------------------------------------------------------------

def judge_one(tmp_path, split, reply, stop="end_turn"):
    """Judge a run file holding one answer to the first `split` question, with the model scripted to `reply`;
    returns the judged rows."""
    from eval import judge
    from eval.build_questions import load_questions
    q = load_questions(split)[0]
    run = tmp_path / f"A_{split}.jsonl"
    run.write_text(json.dumps({"qid": q["qid"], "system": "A", "answer": "x", "error": None}) + "\n")
    llm.set_backend(lambda req: _reply(reply, stop=stop))
    out = asyncio.run(judge.judge_run(run))
    return [json.loads(line) for line in out.read_text().splitlines()]


# a truncated or malformed judge reply is not a verdict of "incorrect"
@pytest.mark.parametrize("reply,stop", [('{"verdict": "corr', "max_tokens"), ("[1, 2]", "end_turn"), ("no json", "end_turn")])
def test_judge_failure_is_none_not_incorrect(tmp_path, reply, stop):
    (row,) = judge_one(tmp_path, "tune", reply, stop)
    assert row["correct"] is None and row["judge_error"]


def test_judge_handles_fresh_questions(tmp_path):
    assert len(judge_one(tmp_path, "fresh", '{"verdict": "correct", "reason": "r"}')) == 1


def test_judge_gets_room_to_think():
    from eval import judge
    seen = []
    llm.set_backend(lambda req: seen.append(req) or _reply('{"verdict": "correct", "reason": "r"}'))
    asyncio.run(judge.grade("q", "gold", "-", "cand"))
    assert seen[0]["max_tokens"] >= 2000
