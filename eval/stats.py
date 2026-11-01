"""Metrics, paired bootstrap intervals, results table and accuracy-vs-cost chart.

    python -m eval.stats --split report            # reads eval/runs/*_report.judged.jsonl
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path

import numpy as np

import config

RUNS = Path(os.environ.get("RAG_RUNS_DIR") or config.ROOT / "eval" / "runs")
RESULTS = Path(os.environ.get("RAG_RESULTS_DIR") or config.ROOT / "eval" / "results")


def paired_bootstrap(a, b, n: int = 10_000, seed: int = 0):
    """Accuracy difference A - B on the same questions (1 = correct, 0 = wrong), with a 95% bootstrap CI."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    idx = np.random.default_rng(seed).integers(0, len(a), size=(n, len(a)))
    diffs = a[idx].mean(axis=1) - b[idx].mean(axis=1)
    return a.mean() - b.mean(), np.percentile(diffs, [2.5, 97.5])


def page_hit(row: dict, k: int = 5) -> bool:
    """Evidence page (any gold page of the gold filing) among the first k retrieved pages."""
    top = [tuple(p) for p in row.get("retrieved_pages") or []][:k]
    return any((row.get("doc_id"), g) in top for g in row.get("gold_pages") or [])


def scored(r: dict) -> bool:
    """Counts toward accuracy: judged rows, plus run errors (a crash is a wrong answer)."""
    return bool(r.get("error")) or r.get("correct") is not None


def is_correct(r: dict) -> bool:
    return not r.get("error") and r.get("correct") is True


def load(split: str) -> dict[str, dict[str, dict]]:
    """Judged rows per run, restricted to questions currently in `split`; label/gold come from the
    current question file (labels may have been reviewed after the run)."""
    from eval.build_questions import load_questions
    current = {q["qid"]: q for q in load_questions(split)}
    runs = {}
    for p in sorted(RUNS.glob(f"*_{split}.judged.jsonl")):
        name = p.name.split(f"_{split}")[0]
        rows = {}
        for line in p.open():
            r = json.loads(line)
            if r["qid"] in current:
                q = current[r["qid"]]
                rows[r["qid"]] = {**r, "label": q["label"], "doc_id": q["doc_id"], "gold_pages": q["gold_pages"]}
        runs[name] = rows
    return runs


def summarize(runs: dict[str, dict[str, dict]]) -> list[dict]:
    table = []
    for name, rows in runs.items():
        sc = [r for r in rows.values() if scored(r)]
        ok = [r for r in sc if not r.get("error")]
        row = {"system": name, "n": len(sc), "errors": len(sc) - len(ok), "judge_failures": len(rows) - len(sc)}
        for label in (None, "lookup", "analysis"):
            sub = [r for r in sc if label is None or r["label"] == label]
            key = label or "all"
            row[f"acc_{key}"] = np.mean([is_correct(r) for r in sub]) if sub else float("nan")
            row[f"n_{key}"] = len(sub)
        row["recall@5"] = np.mean([page_hit(r) for r in sc]) if sc else float("nan")
        row["cost_per_q"] = np.mean([r["cost"] for r in ok]) if ok else float("nan")
        lat = [r["latency"] for r in ok if r.get("cached_calls", 0) == 0] or [r["latency"] for r in ok]
        row["p50_s"], row["p95_s"] = (np.percentile(lat, 50), np.percentile(lat, 95)) if lat else (np.nan, np.nan)
        row["latency_uncached"] = all(r.get("cached_calls", 0) == 0 for r in ok)
        routed = [r for r in ok if (r.get("trace") or {}).get("route")]
        if routed:
            row["router_acc"] = np.mean([r["trace"]["route"]["kind"] == r["label"] for r in routed])
            row["deep_share"] = np.mean([r["path"] != "fast" for r in ok])
        table.append(row)
    return table


def comparisons(runs: dict[str, dict[str, dict]], pairs: list[tuple[str, str]]) -> list[dict]:
    out = []
    for x, y in pairs:
        if x not in runs or y not in runs:
            continue
        for label in (None, "lookup", "analysis"):
            qids = sorted(q for q in runs[x] if q in runs[y] and scored(runs[x][q]) and scored(runs[y][q])
                          and (label is None or runs[x][q]["label"] == label))
            if len(qids) < 2:
                continue
            d, (lo, hi) = paired_bootstrap([is_correct(runs[x][q]) for q in qids], [is_correct(runs[y][q]) for q in qids])
            out.append({"pair": f"{x} − {y}", "subset": label or "all", "n": len(qids), "diff": d, "lo": lo, "hi": hi})
    return out


def handcheck_agreement() -> dict | None:
    p = config.ROOT / "eval" / "handcheck.csv"
    if not p.exists():
        return None
    rows = [r for r in csv.DictReader(p.open()) if r["human"].strip().lower() in ("correct", "incorrect")]
    if not rows:
        return None
    agree = sum(r["human"].strip().lower() == r["judge"] for r in rows)
    return {"n": len(rows), "agree": agree, "rate": agree / len(rows)}


def fmt(x, pct=True):
    return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else (f"{100 * x:.1f}%" if pct else f"{x:.4f}")


def write_report(split: str) -> Path:
    runs = load(split)
    table = summarize(runs)
    names = sorted(runs)
    pairs = [("B", "A"), ("C", "A"), ("C", "B"), ("D", "C"), ("A", "A-norerank"),
             ("A", "A-v1"), ("B", "B-v1"), ("C", "C-v1"), ("C", "B-v1")]  # v2 vs the frozen v1 system
    comp = comparisons(runs, pairs)
    RESULTS.mkdir(parents=True, exist_ok=True)
    lines = [f"# Results — {split} split", "",
             "| System | n | Accuracy | Lookup | Analysis | Page recall@5 | Router acc. | Deep share | Cost/q | p50 s | p95 s |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    notes = []
    for r in sorted(table, key=lambda r: r["system"]):
        lines.append(f"| {r['system']} | {r['n']} | {fmt(r['acc_all'])} | {fmt(r['acc_lookup'])} (n={r['n_lookup']}) | "
                     f"{fmt(r['acc_analysis'])} (n={r['n_analysis']}) | {fmt(r['recall@5'])} | {fmt(r.get('router_acc'))} | "
                     f"{fmt(r.get('deep_share'))} | ${r['cost_per_q']:.4f} | {r['p50_s']:.1f} | {r['p95_s']:.1f}"
                     f"{'' if r['latency_uncached'] else '*'} |")
        if r["errors"] or r["judge_failures"]:
            notes.append(f"{r['system']}: {r['errors']} run error(s) counted as wrong; "
                         f"{r['judge_failures']} judge failure(s) excluded (re-run eval.judge).")
    lines += [""] + notes + ["", "\\* latency includes cached LLM calls (use run_eval --no-cache for real latency).", "",
              "## Paired bootstrap (95% CI, 10,000 resamples)", "", "| Difference | Subset | n | Δ accuracy | 95% CI |",
              "|---|---|---|---|---|"]
    for c in comp:
        lines.append(f"| {c['pair']} | {c['subset']} | {c['n']} | {100 * c['diff']:+.1f} pts | "
                     f"[{100 * c['lo']:+.1f}, {100 * c['hi']:+.1f}] |")
    hc = handcheck_agreement()
    lines += ["", f"Judge vs hand-check agreement: {hc['agree']}/{hc['n']} ({100 * hc['rate']:.0f}%)" if hc
              else "Judge hand-check: not yet filled (eval/handcheck.csv).",
              "", "Page recall@5: share of questions whose gold evidence page (in the gold filing) is among the first "
              "5 retrieved pages. Fast path: pages of the reranked chunks in rank order. Deep path: pages the tree "
              "agent cited as evidence, documents in shortlist order.", ""]
    out = RESULTS / f"results_{split}.md"
    out.write_text("\n".join(lines))
    _chart(table, RESULTS / f"accuracy_vs_cost_{split}.png", split)
    print("\n".join(lines))
    return out


def _chart(table: list[dict], path: Path, split: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6, 4), dpi=150)
    for r in table:
        ax.scatter(r["cost_per_q"] * 100, r["acc_all"] * 100, s=60, color="#2a6fdb")
        ax.annotate(r["system"], (r["cost_per_q"] * 100, r["acc_all"] * 100), textcoords="offset points", xytext=(6, 4))
    ax.set_xlabel("Cost per question (US cents)")
    ax.set_ylabel("Answer accuracy (%)")
    ax.set_title(f"Accuracy vs cost — {split} split")
    ax.grid(alpha=0.3)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="report")
    write_report(ap.parse_args().split)
