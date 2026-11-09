"""Strict and adjudicated FinanceBench scores for one judged run.

The strict score is the judge against FinanceBench's gold answers (eval/judge.py). The adjudicated score also accepts
the documented alternative answers in eval/financebench_adjudication.json: an answer graded incorrect on a reviewed
question is graded again, by the same judge and prompt, against the accepted alternative. Nothing else changes: the
same answers, the same judge, the same 150 questions in the denominator. Always quote both scores.

    PYTHONPATH=$PWD uv run python -m eval.financebench_adjudicate eval/runs/C-v4_fb150.judged.jsonl
Writes <run>.adjudicated.json next to the run.
"""
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

from eval.financebench150 import questions
from eval.judge import CITE, grade

ADJ = Path(__file__).parent / "financebench_adjudication.json"


async def main(path: Path) -> dict:
    adj = json.loads(ADJ.read_text())
    entries = {e["qid"]: e for e in adj["entries"]}
    qs = {q["qid"]: q for q in questions()}
    rows = {json.loads(l)["qid"]: json.loads(l) for l in path.open()}

    async def regrade(r):
        e, q = entries[r["qid"]], qs[r["qid"]]
        ok, why, cost = await grade(q["question"], e["accepted"], e["basis"], CITE.sub("", r["answer"]).strip())
        return r["qid"], ok, why, cost

    todo = [r for r in rows.values() if r["correct"] is False and r["qid"] in entries]
    regraded = await asyncio.gather(*(regrade(r) for r in todo))
    credited = {qid: why for qid, ok, why, _ in regraded if ok}
    strict = sum(r["correct"] is True for r in rows.values())
    by_kind = Counter(entries[q]["kind"] for q in credited)
    res = {"run": path.name, "status": adj["status"], "n": len(rows),
           "strict": {"right": strict, "pct": round(100 * strict / len(rows), 1)},
           "adjudicated": {"right": strict + len(credited), "pct": round(100 * (strict + len(credited)) / len(rows), 1)},
           "credited_by_kind": dict(by_kind),
           "credited": {q: entries[q]["kind"] for q in credited},
           "reviewed_but_still_wrong": {qid: why for qid, ok, why, _ in regraded if not ok},
           "still_wrong_not_reviewed": sorted(q for q, r in rows.items() if r["correct"] is not True and q not in credited and q not in entries),
           "regrade_cost": round(sum(c for *_, c in regraded), 4)}
    out = path.with_name(path.name.replace(".judged.jsonl", ".adjudicated.json"))
    out.write_text(json.dumps(res, indent=2) + "\n")
    return res


if __name__ == "__main__":
    print(json.dumps(asyncio.run(main(Path(sys.argv[1]))), indent=2))
