"""Compare systems A (vector only), B (tree only) and C (CtrlAsk, routed) on the graded runs: accuracy per difficulty
level, whether retrieval reached the gold pages, speed, cost, C's routing; lists every miss with the grader's reason.
Writes results.json next to this file.

    uv run python eval/long_doc_rp2350/tally.py
"""
import json
import statistics
from dataclasses import asdict, dataclass, field
from pathlib import Path

HERE = Path(__file__).parent
LEVELS = ("lookup", "semantic", "reasoning", "multihop")
NAMES = {"A": "Vector only", "B": "Tree only", "C": "CtrlAsk (routed)"}


@dataclass
class SystemScore:
    system: str
    right: int = 0
    graded: int = 0
    errors: int = 0
    by_level: dict = field(default_factory=dict)
    some_gold_page: int = 0
    all_gold_pages: int = 0
    median_s: float = 0.0
    p90_s: float = 0.0
    usd_per_q: float = 0.0
    paths: dict = field(default_factory=dict)
    misses: list = field(default_factory=list)


def score(system: str, qs: dict) -> SystemScore | None:
    f = HERE / "runs" / f"{system}.judged.jsonl"
    if not f.exists():
        return None
    rows = list({r["qid"]: r for r in map(json.loads, f.open())}.values())
    ok = [r for r in rows if not r.get("error") and r.get("correct") is not None]
    s = SystemScore(system, right=sum(r["correct"] for r in ok), graded=len(ok), errors=len(rows) - len(ok))
    for lvl in LEVELS:
        at = [r for r in ok if qs[r["qid"]]["type"] == lvl]
        s.by_level[lvl] = [sum(r["correct"] for r in at), len(at)]
    for r in ok:
        got = {p for _, p in r.get("retrieved_pages", [])}
        gold = set(qs[r["qid"]]["gold_pages"])
        s.some_gold_page += bool(got & gold)
        s.all_gold_pages += gold <= got
        s.paths[r["path"]] = s.paths.get(r["path"], 0) + 1
        if not r["correct"]:
            s.misses.append({"qid": r["qid"], "level": qs[r["qid"]]["type"], "question": qs[r["qid"]]["question"],
                             "gold": qs[r["qid"]]["answer"], "reason": r.get("judge_reason")})
    lat = sorted(r["latency"] for r in ok)
    s.median_s, s.p90_s = round(statistics.median(lat), 1), round(lat[int(0.9 * (len(lat) - 1))], 1)
    s.usd_per_q = round(statistics.mean(r["cost"] for r in ok), 4)
    return s


def main():
    qs = {r["qid"]: r for l in (HERE / "questions.jsonl").open() for r in json.loads(l)["rows"]}
    print(f"{len(qs)} questions: " + ", ".join(f"{sum(q['type'] == l for q in qs.values())} {l}" for l in LEVELS) + "\n")
    head = f"{'system':<18} {'right':>7}" + "".join(f"{l:>11}" for l in LEVELS) + f" {'gold pg':>8} {'all gold':>9} {'med s':>6} {'p90 s':>6} {'$/q':>7}"
    print(head)
    scores = [s for s in (score(x, qs) for x in "ABC") if s]
    for s in scores:
        lv = "".join(f"{f'{a}/{b}':>11}" for a, b in s.by_level.values())
        print(f"{NAMES[s.system]:<18} {s.right:>3}/{s.graded:<3}{lv} {s.some_gold_page:>8} {s.all_gold_pages:>9} {s.median_s:>6} {s.p90_s:>6} {s.usd_per_q:>7}")
        if s.errors:
            print(f"{'':<18} {s.errors} run or grading errors")
    for s in scores:
        if s.system == "C":
            print(f"\nCtrlAsk paths: {s.paths}")
    for s in scores:
        for m in s.misses:
            print(f"\n{s.system} MISS {m['qid']} [{m['level']}] {m['question'][:120]}\n   gold: {m['gold'][:150]}\n   grader: {str(m['reason'])[:180]}")
    (HERE / "results.json").write_text(json.dumps({s.system: asdict(s) for s in scores}, indent=1) + "\n")


if __name__ == "__main__":
    main()
