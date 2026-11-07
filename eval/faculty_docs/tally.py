"""CtrlAsk's accuracy on the faculty-category documents (administration, evaluation, funding), from the graded runs.

    python eval/faculty_docs/tally.py      # reads sources.json, questions.jsonl, runs/C.judged.jsonl; writes results.json
"""
import json
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

HERE = Path(__file__).parent


@dataclass
class Score:
    right: int = 0
    asked: int = 0

    def add(self, ok: bool) -> None:
        self.right += ok
        self.asked += 1


@dataclass
class Category:
    total: Score = field(default_factory=Score)
    by_type: dict[str, Score] = field(default_factory=dict)
    by_document: dict[str, Score] = field(default_factory=dict)


def main() -> None:
    sources = {s["doc_id"]: s for s in json.loads((HERE / "sources.json").read_text())}
    questions = {r["qid"]: r for line in (HERE / "questions.jsonl").open() for r in json.loads(line)["rows"]}
    judged = list({r["qid"]: r for r in map(json.loads, (HERE / "runs" / "C.judged.jsonl").open())}.values())

    cats: dict[str, Category] = {}
    misses, paths, cost = [], Counter(), 0.0
    for r in judged:
        src, q, ok = sources[r["doc_id"]], questions[r["qid"]], bool(r["correct"])
        cat = cats.setdefault(src["category"], Category())
        cat.total.add(ok)
        cat.by_type.setdefault(q["type"], Score()).add(ok)
        cat.by_document.setdefault(src["title"], Score()).add(ok)
        paths[r.get("path") or "error"] += 1
        cost += r.get("cost") or 0.0
        if not ok:
            misses.append({"category": src["category"], "title": src["title"], "question": q["question"], "gold": q["answer"],
                           "answer": r.get("answer"), "judge_reason": r.get("judge_reason")})

    total = Score(sum(c.total.right for c in cats.values()), sum(c.total.asked for c in cats.values()))
    results = {"by_category": {k: asdict(v) for k, v in cats.items()}, "total": asdict(total), "paths": dict(paths),
               "answer_cost_usd": round(cost, 4), "judge_failures": sum(r.get("judge_error") is not None for r in judged),
               "misses": misses}
    (HERE / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))

    for name, c in cats.items():
        types = ", ".join(f"{t} {s.right}/{s.asked}" for t, s in c.by_type.items())
        print(f"{name:<28} {c.total.right}/{c.total.asked} right  ({types})")
        for title, s in c.by_document.items():
            print(f"    {s.right}/{s.asked}  {title}")
    print(f"TOTAL {total.right}/{total.asked}  paths {dict(paths)}  answer cost ${cost:.4f}  "
          f"judge failures {results['judge_failures']}  misses {len(misses)}")


if __name__ == "__main__":
    main()
