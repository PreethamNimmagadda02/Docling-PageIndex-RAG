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
SPLIT_FILE = EVAL / "split.json"   # frozen assignments: a qid's split and the smoke set never change once written
V3_OUT = EVAL / "v3_questions.jsonl" # second held-out test: the 52 filings left over after the fresh test
FRESH_OUT = EVAL / "fresh_questions.jsonl"  # held-out test added after the v1 report run; never tuned on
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


# Draft labels for the 9 unlabeled fresh-test questions (same definitions as above).
FRESH_DRAFT_LABELS = {"00591": "analysis", "00651": "analysis", "01484": "analysis", "00299": "analysis",
                      "02119": "analysis", "00705": "analysis", "00882": "analysis", "00859": "analysis",
                      "02024": "lookup"}
# Draft labels for the 9 unlabeled v3 held-out questions (same definitions above).
V3_DRAFT_LABELS = {"01935": "lookup", "01936": "lookup", "00839": "analysis", "00822": "analysis",
                   "01487": "analysis", "00394": "analysis", "02049": "analysis", "00407": "analysis",
                   "01482": "lookup"}


def load_financebench(doc_ids=DOC_IDS, drafts=DRAFT_LABELS) -> list[dict]:
    rows = [json.loads(l) for l in open(config.FB_DIR / "financebench_open_source.jsonl")]
    out = []
    for q in rows:
        if q["doc_name"] not in doc_ids:
            continue
        short = q["financebench_id"][-5:]
        label = fb_label(q["question_reasoning"])
        out.append({
            "qid": q["financebench_id"], "source": "financebench", "doc_id": q["doc_name"],
            "question": q["question"], "answer": q["answer"], "justification": q.get("justification") or "",
            # FinanceBench pages count from 0; Docling counts from 1.
            "gold_pages": sorted({e["evidence_page_num"] + 1 for e in q["evidence"] if e["doc_name"] == q["doc_name"]}),
            "label": label or drafts[short],
            "label_source": "question_reasoning" if label else "draft",
            "question_type": q["question_type"],
        })
    return out


def load_mine() -> list[dict]:
    items = yaml.safe_load(MINE.read_text()) or []
    out = []
    for i, q in enumerate(items):
        if not q.get("qid"):
            raise ValueError(f"my_questions.yaml entry {i} has no qid; qids must be explicit and stable")
        assert q["doc_id"] in DOC_IDS, f"unknown doc_id {q['doc_id']}"
        assert q["label"] in ("lookup", "analysis")
        out.append({"qid": q["qid"], "source": "mine", "doc_id": q["doc_id"],
                    "question": q["question"], "answer": str(q["answer"]), "justification": q.get("notes", ""),
                    "gold_pages": sorted(int(p) for p in q["pages"]), "label": q["label"],
                    "label_source": q.get("label_source", "author"), "question_type": "hand-written"})
    return out


def apply_review(qs: list[dict]) -> None:
    """Write/refresh the review CSV for draft labels; apply any label the user changed there."""
    existing = {r["qid"]: r for r in csv.DictReader(REVIEW.open())} if REVIEW.exists() else {}
    rows = []
    for q in qs:
        if q["label_source"] != "draft":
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


def _frozen() -> dict:
    return json.loads(SPLIT_FILE.read_text()) if SPLIT_FILE.exists() else {"split": {}, "smoke": []}


def split(qs: list[dict], frozen: dict) -> None:
    """Questions already in the frozen split keep it forever (relabeling never moves them). New questions
    are assigned per (source, label) stratum to whichever half has fewer, ties by a seeded coin."""
    rng = random.Random(SEED)
    assigned = frozen["split"]
    for q in qs:
        if q["qid"] in assigned:
            q["split"] = assigned[q["qid"]]
    new = sorted((q for q in qs if q["qid"] not in assigned), key=lambda q: q["qid"])
    rng.shuffle(new)
    for q in sorted(new, key=lambda q: (q["source"], q["label"])):
        stratum = [x["split"] for x in qs if "split" in x and (x["source"], x["label"]) == (q["source"], q["label"])]
        t, r = stratum.count("tune"), stratum.count("report")
        q["split"] = "tune" if t < r else "report" if r < t else rng.choice(["tune", "report"])
        assigned[q["qid"]] = q["split"]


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
    frozen = _frozen()
    split(qs, frozen)
    if not frozen["smoke"]:
        frozen["smoke"] = sorted(smoke_ids(qs))
    smoke = set(frozen["smoke"])
    for q in qs:
        q["smoke"] = q["qid"] in smoke
    SPLIT_FILE.write_text(json.dumps(frozen, indent=1, sort_keys=True))
    with OUT.open("w") as f:
        for q in sorted(qs, key=lambda q: (q["source"], q["qid"])):
            f.write(json.dumps(q) + "\n")
    return qs


def _build_heldout(ids: list[str], drafts: dict, out_path, split: str) -> list[dict]:
    qs = load_financebench(ids, drafts)
    for q in qs:
        q["split"], q["smoke"], q["source"] = split, False, f"financebench_{split}"
    with out_path.open("w") as f:
        for q in sorted(qs, key=lambda q: q["qid"]):
            f.write(json.dumps(q) + "\n")
    return qs


def build_fresh() -> list[dict]:
    from ingest.corpus import FRESH_DOC_IDS
    return _build_heldout(FRESH_DOC_IDS, FRESH_DRAFT_LABELS, FRESH_OUT, "fresh")


def build_v3() -> list[dict]:
    from ingest.corpus import V3_DOC_IDS
    return _build_heldout(V3_DOC_IDS, V3_DRAFT_LABELS, V3_OUT, "v3")


HELDOUT = {"fresh": FRESH_OUT, "v3": V3_OUT}


def load_questions(split_name: str | None = None, smoke: bool = False) -> list[dict]:
    if split_name in HELDOUT:
        return [json.loads(l) for l in HELDOUT[split_name].open()]
    qs = [json.loads(l) for l in OUT.open()]
    if split_name:
        qs = [q for q in qs if q["split"] == split_name]
    if smoke:
        qs = [q for q in qs if q["smoke"]]
    return qs


if __name__ == "__main__":
    import collections
    build_fresh()
    build_v3()
    qs = build()
    c = collections.Counter((q["source"], q["label"], q["split"]) for q in qs)
    for k in sorted(c):
        print(k, c[k])
    print("total", len(qs), "smoke", sum(q["smoke"] for q in qs),
          "label sources", collections.Counter(q["label_source"] for q in qs))
