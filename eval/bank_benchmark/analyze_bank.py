"""Metrics of the bank benchmark from the judged runs.

    python analyze_bank.py QUESTIONS.jsonl OUT_DIR RESULTS.json
Accuracy intervals resample whole DOCUMENTS (the 5 questions of a document are not independent), 2000 times.
"""
import json
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

qpath, d, outp = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
docs = [json.loads(l) for l in qpath.open()]
Q = {r["qid"]: r for rec in docs for r in rec["rows"]}
SYS = [s for s in "ABC" if (d / f"{s}.judged.jsonl").exists()]
R = {s: {r["qid"]: r for r in map(json.loads, (d / f"{s}.judged.jsonl").open())} for s in SYS}
rng = random.Random(7)


def pct(x, n):
    return round(100 * x / n, 1) if n else None


def retrieved_gold(r):
    """(any gold page retrieved, in the first 5 retrieved, all gold pages retrieved) for the question's own document."""
    q, got = Q[r["qid"]], [p for dd, p in r["retrieved_pages"] if dd == r["doc_id"]]
    gold = set(q["gold_pages"])
    first5 = [p for dd, p in r["retrieved_pages"][:5] if dd == r["doc_id"]]
    return bool(gold & set(got)), bool(gold & set(first5)), gold <= set(got)


def cited_gold(r):
    q = Q[r["qid"]]
    return any(c["doc_id"] == r["doc_id"] and c["page"] in q["gold_pages"] for c in r["citations"])


def ci(rows_by_doc, stat, n_boot=2000):
    """95% interval of stat(list of rows) resampling documents."""
    keys = list(rows_by_doc)
    vals = []
    for _ in range(n_boot):
        pick = [r for k in rng.choices(keys, k=len(keys)) for r in rows_by_doc[k]]
        vals.append(stat(pick))
    vals.sort()
    return [round(100 * vals[int(0.025 * n_boot)], 1), round(100 * vals[int(0.975 * n_boot) - 1], 1)]


def acc(rows):
    j = [r for r in rows if r["correct"] is not None]
    return sum(r["correct"] for r in j) / len(j) if j else 0.0


def by_doc(rows):
    g = defaultdict(list)
    for r in rows:
        g[r["doc_id"]].append(r)
    return g


def summarize(s, rows):
    ok = [r for r in rows if not r["error"]]
    j = [r for r in ok if r["correct"] is not None]
    hits = [retrieved_gold(r) for r in ok]
    cites = [c for r in ok for c in r["citations"]]
    lat = sorted(r["latency"] for r in ok)
    out = {"questions": len(rows), "errors": len(rows) - len(ok), "judge_failures": len(ok) - len(j),
           "accuracy_pct": pct(sum(r["correct"] for r in j), len(j)), "accuracy_ci95": ci(by_doc(j), acc),
           "gold_page_retrieved_pct": pct(sum(h[0] for h in hits), len(hits)),
           "gold_page_in_first5_pct": pct(sum(h[1] for h in hits), len(hits)),
           "all_gold_pages_retrieved_pct": pct(sum(h[2] for h in hits), len(hits)),
           "gold_page_cited_pct": pct(sum(cited_gold(r) for r in ok), len(ok)),
           "answers_with_a_citation_pct": pct(sum(bool(r["citations"]) for r in ok), len(ok)),
           "citations_in_context_pct": pct(sum(c["in_context"] for c in cites), len(cites)),
           "cost_per_question_usd": round(statistics.mean(r["cost"] for r in ok), 5),
           "tokens_per_question": round(statistics.mean(r["input_tokens"] + r["output_tokens"] for r in ok)),
           "latency_p50_s": round(lat[len(lat) // 2], 1), "latency_p95_s": round(lat[int(0.95 * len(lat)) - 1], 1)}
    # when the right page was retrieved, how often is the answer right; when it was not
    for name, flag in (("accuracy_when_gold_retrieved_pct", True), ("accuracy_when_gold_missed_pct", False)):
        sub = [r for r in j if retrieved_gold(r)[0] is flag]
        out[name] = pct(sum(r["correct"] for r in sub), len(sub))
        out[name.replace("accuracy_", "n_").replace("_pct", "")] = len(sub)
    return out


def split(rows, key):
    g = defaultdict(list)
    for r in rows:
        g[key(r)].append(r)
    return {k: {"n": len(v), "accuracy_pct": pct(sum(bool(r["correct"]) for r in v if r["correct"] is not None), sum(r["correct"] is not None for r in v)),
                "gold_page_retrieved_pct": pct(sum(retrieved_gold(r)[0] for r in v if not r["error"]), sum(not r["error"] for r in v))}
            for k, v in sorted(g.items())}


res = {"systems": SYS, "documents": len(docs), "questions_written": len(Q), "per_system": {}, "by_type": {}, "by_group": {},
       "by_size": {}, "paired": {}}
size = lambda r: next(("<=10 pages" if n <= 10 else "11-50 pages" if n <= 50 else "51-150 pages" if n <= 150 else ">150 pages") for n in [PAGES[r["doc_id"]]])
import urllib.request
PAGES = {x["doc_id"]: x["num_pages"] for x in json.load(urllib.request.urlopen("http://127.0.0.1:8077/documents"))}
for s in SYS:
    rows = list(R[s].values())
    res["per_system"][s] = summarize(s, rows)
    res["by_type"][s] = split(rows, lambda r: r["type"])
    res["by_group"][s] = split(rows, lambda r: "filings (asked unpinned)" if r["filing"] else "other documents (pinned)")
    res["by_size"][s] = split(rows, size)

# document selection on the unpinned filings, and the router
for s in SYS:
    fil = [r for r in R[s].values() if r["filing"] and not r["error"]]
    sel = [r for r in fil if (r["trace"] or {}).get("doc_select")]
    right = sum(r["doc_id"] in (r["trace"]["doc_select"]["doc_ids"] or []) for r in sel)
    res["per_system"][s]["doc_selection"] = {"asked_unpinned": len(fil), "selector_named_the_right_filing_pct": pct(right, len(sel)),
                                               "selector_named_nothing_pct": pct(sum(not r["trace"]["doc_select"]["doc_ids"] for r in sel), len(sel))}
if "C" in R:
    paths = defaultdict(list)
    for r in R["C"].values():
        if not r["error"]:
            paths[r["path"]].append(r)
    res["router_C"] = {p: {"n": len(v), "share_pct": pct(len(v), sum(len(x) for x in paths.values())),
                           "accuracy_pct": pct(sum(bool(r["correct"]) for r in v if r["correct"] is not None), sum(r["correct"] is not None for r in v)),
                           "cost_per_question_usd": round(statistics.mean(r["cost"] for r in v), 5)} for p, v in sorted(paths.items())}

# paired differences (same questions), resampling documents
for a, b in (("C", "A"), ("C", "B"), ("B", "A")):
    if a in R and b in R:
        common = [q for q in R[a] if q in R[b] and R[a][q]["correct"] is not None and R[b][q]["correct"] is not None]
        g = defaultdict(list)
        for q in common:
            g[R[a][q]["doc_id"]].append((R[a][q]["correct"], R[b][q]["correct"]))
        diff = lambda pairs: sum(x - y for x, y in pairs) / len(pairs)
        keys, vals = list(g), []
        for _ in range(2000):
            vals.append(diff([p for k in rng.choices(keys, k=len(keys)) for p in g[k]]))
        vals.sort()
        allp = [p for v in g.values() for p in v]
        res["paired"][f"{a}-{b}"] = {"n": len(common), "diff_pts": round(100 * diff(allp), 1),
                                    "ci95": [round(100 * vals[50], 1), round(100 * vals[1949], 1)],
                                    f"{a}_only_right": sum(x and not y for x, y in allp), f"{b}_only_right": sum(y and not x for x, y in allp)}

# per document (C if present, else the first system)
main = "C" if "C" in R else SYS[0]
per_doc = defaultdict(lambda: {s: [0, 0] for s in SYS})
for s in SYS:
    for r in R[s].values():
        if r["correct"] is not None:
            per_doc[r["doc_id"]][s][1] += 1
            per_doc[r["doc_id"]][s][0] += bool(r["correct"])
res["per_document"] = {k: {s: f"{v[s][0]}/{v[s][1]}" for s in SYS} | {"title": next(r["title"] for r in Q.values() if r["doc_id"] == k), "pages": PAGES[k]}
                       for k, v in sorted(per_doc.items())}
res["documents_with_a_miss"] = {s: sorted(k for k, v in per_doc.items() if v[s][0] < v[s][1]) for s in SYS}
res["generation"] = {"documents": len(docs), "questions": len(Q), "with_5": sum(len(x["rows"]) == 5 for x in docs),
                     "types": {t: sum(r["type"] == t for r in Q.values()) for t in ("semantic", "reasoning")},
                     "dropped_by_check": {k: sum(x["why"].get(k, 0) for x in docs) for k in ("bad_shape", "quote_not_on_page", "leak", "duplicate")},
                     "cost_usd": round(sum(x["cost"] for x in docs), 3),
                     "semantic_median_words_shared_with_evidence": statistics.median(r["shared_run"] for r in Q.values() if r["type"] == "semantic")}
res["judge_cost_usd"] = round(sum(r["judge_cost"] for s in SYS for r in R[s].values()), 3)
res["run_cost_usd"] = round(sum(r["cost"] for s in SYS for r in R[s].values() if not r["error"]), 3)
outp.write_text(json.dumps(res, indent=1))
print(json.dumps({k: res[k] for k in ("per_system", "paired", "router_C", "generation")}, indent=1)[:6000])
