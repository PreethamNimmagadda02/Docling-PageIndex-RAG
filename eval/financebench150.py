"""All 150 public FinanceBench questions through one system in one run, graded by the same judge as every other
FinanceBench number here (eval/judge.py), then broken down by split, FinanceBench question type and our label.

Setting (default): nothing pinned. Each question searches the shared corpus of 84 filings (RAG_CORPUS=all) and the system must
pick the filing itself, as in the FinanceBench paper's shared-vector-store setting (which had all 360 filings).
Caveat: 74 of the 150 (the tune and report halves) were used while building the system; only the 76 in the fresh and
v3 sets were never tuned on. The breakdown reports both.

    PYTHONPATH=$PWD uv run python -m eval.financebench150 [--system C] [--pinned] [--tag final]
--pinned gives each question its filing instead (the paper's one-store-per-filing setting).
Resumable: answered questions are skipped; rerun after an interruption.
"""
import argparse
import asyncio
import json
import time
from collections import Counter

import config
from eval.build_questions import load_questions
from eval.judge import judge_run
from eval.run_eval import git_commit, run
from eval.stats import RUNS

HELD_OUT = ("fresh", "v3")   # never tuned on


def questions() -> list[dict]:
    qs = [q for q in load_questions() + load_questions("fresh") + load_questions("v3") if q["source"].startswith("financebench")]
    for q in qs:
        q["split"] = q.get("split") or q["source"].removeprefix("financebench_")
    assert len(qs) == 150 and len({q["qid"] for q in qs}) == 150, f"expected the 150 public questions, got {len(qs)}"
    return qs


def report(judged_path, qs: list[dict]) -> dict:
    by_q = {q["qid"]: q for q in qs}
    rows = [json.loads(l) for l in judged_path.open()]
    graded = [r for r in rows if r["correct"] is not None]

    def acc(rs):
        return {"right": sum(r["correct"] for r in rs), "n": len(rs), "pct": round(100 * sum(r["correct"] for r in rs) / max(1, len(rs)), 1)}

    out = {"all": acc(graded),
           "held_out": acc([r for r in graded if by_q[r["qid"]]["split"] in HELD_OUT]),
           "tuned_on": acc([r for r in graded if by_q[r["qid"]]["split"] not in HELD_OUT]),
           "by_split": {s: acc([r for r in graded if by_q[r["qid"]]["split"] == s]) for s in ("tune", "report", "fresh", "v3")},
           "by_question_type": {t: acc([r for r in graded if by_q[r["qid"]].get("question_type") == t])
                                for t in sorted({q.get("question_type") for q in qs}, key=str)},
           "by_label": {l: acc([r for r in graded if by_q[r["qid"]]["label"] == l]) for l in ("lookup", "analysis")},
           "right_filing_picked": sum(by_q[r["qid"]]["doc_id"] in ((r.get("trace") or {}).get("doc_select") or {}).get("doc_ids", [])
                                      for r in graded),
           "gold_page_reached": sum(any(p in by_q[r["qid"]]["gold_pages"] for d, p in r.get("retrieved_pages", []) if d == by_q[r["qid"]]["doc_id"])
                                    for r in graded),
           "paths": dict(Counter(r.get("path") for r in graded)),
           "run_errors": sum(bool(r.get("error")) for r in rows),
           "judge_failures": sum(bool(r.get("judge_error")) for r in rows),
           "answer_cost": round(sum(r.get("cost") or 0 for r in rows), 3),
           "judge_cost": round(sum(r.get("judge_cost") or 0 for r in rows), 3)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", default="C", choices=["A", "B", "C"])
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--pinned", action="store_true", help="give each question its filing (the paper's per-filing setting)")
    ap.add_argument("--tag", default="final")
    a = ap.parse_args()
    qs = questions()
    RUNS.mkdir(parents=True, exist_ok=True)
    name = f"{a.system}-{a.tag}{'-pinned' if a.pinned else ''}_fb150"
    path = RUNS / f"{name}.jsonl"
    (RUNS / f"{name}.meta.json").write_text(json.dumps({
        "name": name, "system": a.system, "questions": "all 150 public FinanceBench", "corpus": config.CORPUS,
        "pinned": a.pinned, "git_commit": git_commit(), "started": time.time(),
        "models": {"fast": config.FAST_MODEL, "answer": config.ANSWER_MODEL, "judge": config.JUDGE_MODEL}}, indent=2))
    for _ in range(3):   # a run error (API rate limit) is retried by the next pass; answered questions are skipped
        asyncio.run(run(a.system, qs, path, a.concurrency, pinned=a.pinned))
        errors = {json.loads(l)["qid"] for l in path.open() if '"error": null' not in l} - \
                 {json.loads(l)["qid"] for l in path.open() if '"error": null' in l}
        if not errors:
            break
        print(f"{len(errors)} questions errored; retrying them in 30 s", flush=True)
        time.sleep(30)
    judged = asyncio.run(judge_run(path))
    res = report(judged, qs)
    (RUNS / f"{name}.summary.json").write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
