"""Build the frozen evaluation set: FinanceBench questions on the 20 filings + hand-written questions.

    python -m eval.build_questions            # writes eval/questions.jsonl and eval/labels_review.csv

Labels: question_reasoning "Information extraction" -> lookup; any other non-empty value -> analysis
(this reproduces the spec's 14 lookup / 28 analysis / 32 unlabeled). The 32 unlabeled questions get
DRAFT labels below, written to eval/labels_review.csv; edit the `label` column there to override.
Split: seeded, stratified by (source, label), 50/50 tune/report. Each source is split on its own so
adding hand-written questions later never reshuffles the FinanceBench split.
"""
from __future__ import annotations

import csv
import json
import random

import yaml

import config
from ingest.corpus import DOC_IDS

EVAL = config.ROOT / "eval"
OUT = EVAL / "questions.jsonl"
REVIEW = EVAL / "labels_review.csv"
MINE = EVAL / "my_questions.yaml"
SEED = 13

# Draft labels for the 32 FinanceBench questions with no question_reasoning (spec definitions:
# lookup = one fact/figure/definition a single passage answers; analysis = comparing, combining or
# calculating across figures, or reasoning across sections). Review in eval/labels_review.csv.
DRAFT_LABELS = {
    "01865": "analysis", "01858": "analysis", "01928": "lookup", "01930": "lookup", "00563": "analysis",
    "00757": "lookup", "01964": "analysis", "01981": "lookup", "00288": "analysis", "00460": "analysis",
    "01902": "analysis", "00464": "lookup", "00494": "lookup", "00585": "analysis", "01488": "lookup",
    "01490": "lookup", "01491": "lookup", "00382": "analysis", "01911": "analysis", "01912": "analysis",
    "01474": "lookup", "01476": "analysis", "00302": "analysis", "00702": "lookup", "02416": "lookup",
    "00283": "lookup", "00724": "analysis", "02419": "lookup", "00601": "lookup", "00603": "lookup",
    "00605": "analysis", "00606": "lookup",
}


def fb_label(reasoning: str | None) -> str | None:
    if not reasoning:
        return None
    return "lookup" if reasoning.strip() == "Information extraction" else "analysis"


def load_financebench() -> list[dict]:
    rows = [json.loads(l) for l in open(config.FB_DIR / "financebench_open_source.jsonl")]
    out = []
    for q in rows:
        if q["doc_name"] not in DOC_IDS:
            continue
        short = q["financebench_id"][-5:]
        label = fb_label(q["question_reasoning"])
        out.append({
            "qid": q["financebench_id"], "source": "financebench", "doc_id": q["doc_name"],
            "question": q["question"], "answer": q["answer"], "justification": q.get("justification") or "",
            # FinanceBench pages count from 0; Docling counts from 1.
            "gold_pages": sorted({e["evidence_page_num"] + 1 for e in q["evidence"] if e["doc_name"] == q["doc_name"]}),
            "label": label or DRAFT_LABELS[short],
            "label_source": "question_reasoning" if label else "draft",
            "question_type": q["question_type"],
        })
    return out


def load_mine() -> list[dict]:
    if not MINE.exists():
        return []
    items = yaml.safe_load(MINE.read_text()) or []
    out = []
    for i, q in enumerate(items):
        assert q["doc_id"] in DOC_IDS, f"unknown doc_id {q['doc_id']}"
        assert q["label"] in ("lookup", "analysis")
        out.append({"qid": q.get("qid") or f"mine_{i:02d}", "source": "mine", "doc_id": q["doc_id"],
                    "question": q["question"], "answer": str(q["answer"]), "justification": q.get("notes", ""),
                    "gold_pages": sorted(int(p) for p in q["pages"]), "label": q["label"],
                    "label_source": q.get("label_source", "author"), "question_type": "hand-written"})
    return out


def apply_review(qs: list[dict]) -> None:
    """Write/refresh the review CSV for draft labels; apply any label the user changed there."""
    existing = {}
    if REVIEW.exists():
        for r in csv.DictReader(REVIEW.open()):
            existing[r["qid"]] = r
    rows = []
    for q in qs:
        if q["label_source"] not in ("draft", "reviewed"):
            continue
        r = existing.get(q["qid"])
        if r and r.get("label") in ("lookup", "analysis") and r["label"] != r.get("draft_label"):
            q["label"], q["label_source"] = r["label"], "reviewed"
        elif r and r.get("reviewed", "").strip().lower() in ("y", "yes", "1", "true"):
            q["label_source"] = "reviewed"
        rows.append({"qid": q["qid"], "doc_id": q["doc_id"], "question": q["question"], "answer": q["answer"][:200],
                     "draft_label": DRAFT_LABELS.get(q["qid"][-5:], ""), "label": q["label"],
                     "reviewed": (r or {}).get("reviewed", "")})
    with REVIEW.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["qid", "doc_id", "question", "answer", "draft_label", "label", "reviewed"])
        w.writeheader()
        w.writerows(rows)


def split(qs: list[dict]) -> None:
    """Stratified 50/50 by (source, label); tune gets the extra item of odd groups alternately."""
    rng = random.Random(SEED)
    groups: dict[tuple, list[dict]] = {}
    for q in sorted(qs, key=lambda q: q["qid"]):
        groups.setdefault((q["source"], q["label"]), []).append(q)
    flip = 0
    for key in sorted(groups):
        g = groups[key]
        rng.shuffle(g)
        n_tune = len(g) // 2 + (len(g) % 2 if flip % 2 == 0 else 0)
        flip += len(g) % 2
        for i, q in enumerate(g):
            q["split"] = "tune" if i < n_tune else "report"


def smoke_ids(qs: list[dict], n: int = 10) -> list[str]:
    """10-question smoke set from the tune half only: 5 lookup + 5 analysis."""
    rng = random.Random(SEED + 1)
    out = []
    for label in ("lookup", "analysis"):
        pool = sorted(q["qid"] for q in qs if q["split"] == "tune" and q["label"] == label)
        rng.shuffle(pool)
        out += pool[: n // 2]
    return out


def build() -> list[dict]:
    qs = load_financebench()
    apply_review(qs)
    qs += load_mine()
    split(qs)
    smoke = set(smoke_ids(qs))
    for q in qs:
        q["smoke"] = q["qid"] in smoke
    with OUT.open("w") as f:
        for q in sorted(qs, key=lambda q: (q["source"], q["qid"])):
            f.write(json.dumps(q) + "\n")
    return qs


def load_questions(split_name: str | None = None, smoke: bool = False) -> list[dict]:
    qs = [json.loads(l) for l in OUT.open()]
    if split_name:
        qs = [q for q in qs if q["split"] == split_name]
    if smoke:
        qs = [q for q in qs if q["smoke"]]
    return qs


if __name__ == "__main__":
    import collections
    qs = build()
    c = collections.Counter((q["source"], q["label"], q["split"]) for q in qs)
    for k in sorted(c):
        print(k, c[k])
    print("total", len(qs), "smoke", sum(q["smoke"] for q in qs),
          "label sources", collections.Counter(q["label_source"] for q in qs))
