"""Failure categories per system on a split, plus ~5 examples each, and a by-source breakdown.

    python -m eval.error_analysis --split report      # writes eval/results/error_analysis_<split>.md
"""
from __future__ import annotations

import argparse
import json
from collections import Counter

import numpy as np

from eval.build_questions import load_questions
from eval.stats import RESULTS, is_correct, load


def category(r: dict) -> str:
    gold = [(r["doc_id"], p) for p in r["gold_pages"]]
    got = [tuple(p) for p in r.get("retrieved_pages") or []]
    if r.get("error"):
        return "run error"
    if r.get("path") == "fast":
        if not any(g in got for g in gold):
            return "retrieval miss (gold page not in reranked chunks)"
        return "reasoning / answer (gold page retrieved)"
    tree = r.get("trace", {}).get("tree") or []
    shortlist = r.get("trace", {}).get("shortlist") or []
    if r["doc_id"] not in shortlist:
        return "wrong document (gold filing not shortlisted)"
    mine = next((t for t in tree if t["doc_id"] == r["doc_id"]), None)
    read = mine["pages_read"] if mine else []
    if any(g in got for g in gold):
        return "reasoning / answer (gold page in evidence)"
    if any(p in read for p in r["gold_pages"]):
        return "read the gold page but did not cite it"
    return "wrong section (gold page never read)"


def main(split: str) -> None:
    runs = load(split)
    qs = {q["qid"]: q for q in load_questions(split)}
    lines = [f"# Error analysis — {split} split", ""]
    lines += ["## Accuracy by question source", "", "| System | FinanceBench | Hand-written |", "|---|---|---|"]
    for name, rows in sorted(runs.items()):
        fb = [is_correct(r) for q, r in rows.items() if qs[q]["source"].startswith("financebench")]
        mine = [is_correct(r) for q, r in rows.items() if qs[q]["source"] == "mine"]
        lines.append(f"| {name} | {np.mean(fb):.1%} (n={len(fb)}) | {np.mean(mine):.1%} (n={len(mine)}) |")
    lines += ["", "Hand-written questions reuse the filings' wording, so they are easier for vector search; "
              "FinanceBench is the harder, more realistic set.", ""]
    for name, rows in sorted(runs.items()):
        wrong = [r for r in rows.values() if not is_correct(r)]
        cats = Counter(category(r) for r in wrong)
        lines += [f"## {name}: {len(wrong)} failures", "", "| Category | Count |", "|---|---|"]
        lines += [f"| {c} | {n} |" for c, n in cats.most_common()]
        lines += ["", "Examples:", ""]
        seen = Counter()
        for r in sorted(wrong, key=lambda r: r["qid"]):
            c = category(r)
            if seen[c] >= 2 or sum(seen.values()) >= 5:
                continue
            seen[c] += 1
            q = qs[r["qid"]]
            lines.append(f"- **{r['qid']}** ({q['label']}, {q['doc_id']}, path {r.get('path')}) — *{c}*. "
                         f"Q: {q['question'][:160]} — Gold: {q['answer'][:120]} — Judge: {r.get('judge_reason', '')[:200]}")
        lines.append("")
    out = RESULTS / f"error_analysis_{split}.md"
    out.write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="report")
    main(ap.parse_args().split)
