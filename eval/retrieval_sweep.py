"""LLM-free sweep of fast-path retrieval settings with the gold filing pinned (the document selector picks
it ~100% of the time on the tune half). Tune half only. Reports gold-page recall in the first 5 pages and
among all pages handed to the answer model."""
from __future__ import annotations

import numpy as np

import config
from eval.build_questions import load_questions
from rag.retrieval.hybrid import hybrid_search
from rag.retrieval.rerank import rerank


def pages(hits):
    return list(dict.fromkeys((h.doc_id, p) for h in hits for p in h.pages))


def main():
    qs = load_questions("tune")
    configs = {"fused20->rr8": (20, 8, True), "fused40->rr8": (40, 8, True), "fused40->rr12": (40, 12, True),
               "fused60->rr12": (60, 12, True), "fused8 (no rr)": (8, None, False), "fused12 (no rr)": (12, None, False)}
    res = {k: {"@5": [], "@ctx": []} for k in configs}
    for q in qs:
        gold = {(q["doc_id"], p) for p in q["gold_pages"]}
        base = hybrid_search(q["question"], [q["doc_id"]], top=60)
        for name, (top, k, rr) in configs.items():
            hits = base[:top]
            sel = rerank(q["question"], hits, top=k) if rr else hits
            pg = pages(sel)
            res[name]["@5"].append(bool(gold & set(pg[:5])))
            res[name]["@ctx"].append(bool(gold & set(pg)))
    for name, r in res.items():
        print(f"{name:16s} recall@5={np.mean(r['@5']):.0%}  gold page in answer context={np.mean(r['@ctx']):.0%}")


if __name__ == "__main__":
    main()
