"""LLM-free retrieval check on every question: page recall@k of the fast path (with and without the
reranker) and whether the gold filing reaches the deep path's top-3 shortlist. Corpus-wide search."""
from __future__ import annotations

import json

import numpy as np

import config
from eval.build_questions import load_questions
from rag.retrieval.hybrid import hybrid_search
from rag.retrieval.rerank import rerank
from rag.retrieval.shortlist import shortlist


def pages_of(hits):
    return list(dict.fromkeys((h.doc_id, p) for h in hits for p in h.pages))


def main():
    qs = load_questions()
    rows = []
    for q in qs:
        hits = hybrid_search(q["question"])
        top_rr = rerank(q["question"], list(hits))
        gold = {(q["doc_id"], p) for p in q["gold_pages"]}
        docs = [d for d, _ in shortlist(hits)]
        rows.append({
            "qid": q["qid"], "label": q["label"], "split": q["split"],
            "hybrid@5": bool(gold & set(pages_of(hits[:config.RERANK_TOP])[:5])),
            "rerank@5": bool(gold & set(pages_of(top_rr)[:5])),
            "hybrid@20chunks": bool(gold & set(pages_of(hits))),
            "gold_doc_in_shortlist": q["doc_id"] in docs,
            "gold_doc_top1": bool(docs) and docs[0] == q["doc_id"],
        })
    out = config.ROOT / "eval" / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / "retrieval_check.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    for label in (None, "lookup", "analysis"):
        sub = [r for r in rows if label is None or r["label"] == label]
        print(f"{label or 'all':9s} n={len(sub):3d} " + "  ".join(
            f"{k}={np.mean([r[k] for r in sub]):.0%}" for k in
            ("hybrid@5", "rerank@5", "hybrid@20chunks", "gold_doc_in_shortlist", "gold_doc_top1")))


if __name__ == "__main__":
    main()
