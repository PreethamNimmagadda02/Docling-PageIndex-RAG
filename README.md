# RAG over long PDFs with Docling + PageIndex

Question answering over 20 long FinanceBench filings (2,720 pages) with page- and block-level citations,
and an evaluation of when PageIndex-style tree search beats hybrid vector search, and at what cost.

Each filing is parsed once with Docling. One adapter turns the parsed document into everything both indexes need,
so chunks, tree sections, pages and bounding boxes share one ID space:

- **Document selection** — one Haiku call matches the company, form and period a question names against a catalog of
  filing titles and descriptions; search is scoped to the chosen filing(s), corpus-wide when unsure.
- **Fast path** — hybrid search (pgvector HNSW + Postgres full-text, fused with RRF, top 60) → bge-reranker (top 12)
  → evidence gate.
- **Deep path** — shortlist the top 3 documents → one tree-search agent per document, in parallel, navigating a
  PageIndex-format tree with two read-only tools (`get_document_structure`, `get_page_content`).
- **Router** — Claude Haiku 5.5 classifier picks the path; fast answers without enough evidence escalate.
  On the deep path, system C keeps the reranked chunks as backup evidence behind the agent's pages.
- **Answers** cite `<cite doc page block/>`; a code check confirms every cited block was retrieved; the UI draws the
  cited block's bounding box on the page image.

## Quick start

```bash
cp .env.example .env              # add ANTHROPIC_API_KEY
uv sync
./scripts/demo.sh                 # the whole stack in one command (below)

# one-time ingestion, in a second terminal while the stack is up (≈40 min parse on an M2 Pro).
# The PDFs go into storage (pdfs/<id>.pdf), e.g.
#   uv run python -m rag.storage put pdfs/AMD_2022_10K.pdf path/to/AMD_2022_10K.pdf   (or ./scripts/fetch_fresh.sh)
uv run python -m ingest.parse --all                 # Docling → storage: parsed/<id>.json + pages/<id>/<n>.png
uv run python -m ingest.run --all                   # adapter → chunks → bge-small embeddings → Postgres
uv run python -m ingest.run --all --skip-load --summarize   # Haiku node summaries + descriptions (≈$1)
```

**One command starts everything.** `./scripts/demo.sh` starts Docker Desktop if it is not running, brings up Postgres 17 +
pgvector (:5433), MinIO (S3 :9100, console :9101) and Redis (:6380), then the API (:8077) and the Streamlit UI
(:8501), and prints the URLs. It is safe to run again: anything already up is reused. Ctrl-C stops the API and UI it
started; the containers keep running (`docker compose stop` stops them). Ports can be changed with `API_PORT` and
`UI_PORT`. In VS Code the same script runs by itself whenever the folder is opened (`.vscode/tasks.json`, task
"Start RAG stack"); VS Code asks once to allow automatic tasks. Run it by hand with *Terminal → Run Task*.

**Where things are stored.** Postgres holds everything the search needs (page text, block boxes, chunks and
embeddings, the section tree, descriptions). Object storage (MinIO) holds the files: source PDFs, Docling's parsed JSON
and the page images (`pdfs/`, `parsed/`, `pages/`, plus `uploads/` status files); browse it at
http://127.0.0.1:9101 (user `rag`, password `ragminio123`); it also holds the FinanceBench question file
(`inputs/financebench/`), which is only needed to rebuild `eval/*_questions.jsonl`. The Claude reply cache is in Redis
(`llmcache:<hash>` keys, persisted, never evicted), so an evaluation rerun costs nothing. The project has no `data/`
folder any more. Settings: `STORAGE`, `S3_ENDPOINT`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` (point them at AWS S3,
or set `STORAGE=local` for a folder with no MinIO) and `CACHE_BACKEND`, `REDIS_URL` (`CACHE_BACKEND=file` for a folder
cache). If Redis is down, answers still work but every call
is billed; `eval.run_eval` refuses to start without the cache.

No API key yet? `RAG_FAKE_LLM=1` swaps Claude for a scripted stand-in so the API, UI and eval plumbing run offline.

## Ask about your own PDF

In the UI sidebar, **Your PDFs → Upload a PDF and ask about it → Upload and index**. The file is parsed and indexed in
the background (about 20 seconds for a 5-page filing, roughly a minute per 50 pages; a progress line shows the stage),
then pinned automatically, so the next question searches only that document. There is one list: the **Pin documents**
dropdown shows your uploads first (📄), then the PDF bank (📚), then the filings. An upload stays until you remove it,
so after a browser reload or on a later day you select it again from the dropdown. To remove one, select it there,
press **🗑 Remove** under the list and confirm the warning (**Yes, remove**); Cancel keeps it. PDFs in the bank cannot be removed from the UI or the API (HTTP 403); a finished
upload joins the bank with `python -m ingest.upload --bank add UPLOAD_<id> ...` (`--bank remove` takes it out again).
Like every upload, bank PDFs are searched only when pinned: they never enter the shared corpus, so the 84-filing
evaluation corpus and its frozen results cannot change.

- **Limits:** text PDFs only, up to 50 MB and 300 pages (`UPLOAD_MAX_MB`, `UPLOAD_MAX_PAGES`). A scanned PDF is
  refused with a clear message because OCR is off. Password-protected and damaged files are refused too. DOCX is not
  supported: Docling's DOCX reader has no page numbers or bounding boxes, and the citations are page-based.
- **Isolation:** an upload gets an id like `UPLOAD_1a77be68a4dd` and is searched **only** when named in `doc_filter`
  (the UI does this for you). It is not listed in `/documents`, never enters the shared corpus or document selection,
  and cannot change any evaluation result. There is no login: every upload is listed in the dropdown and by
  `GET /uploads` to everyone who can reach the app, and anyone can pin or remove it, so treat the app as local.
- **Summaries:** every section gets a Haiku summary, and a call that fails (a rate limit on a document with hundreds of
  sections, say) is retried after 20, 60 and 120 seconds. A section that still fails is left without a summary instead
  of discarding the rest, the upload says how many were skipped, and
  `python -m ingest.run --skip-load --summarize UPLOAD_<id>` fills in only the missing ones.
- **Failures:** a PDF that cannot be indexed (for example a scan) is refused with the reason, and its PDF, parsed
  data and page images are deleted; the UI also clears the leftover status file.
- **Queue:** one document is processed at a time (Docling is memory-heavy); a fourth pending upload gets HTTP 429.
- **Answers:** the answer prompts are written for financial filings, so expect weaker results on other kinds of PDF; this
  was not evaluated. The stored description of an upload uses a neutral prompt (and falls back to title plus sections
  if the model declines), because the filing prompt made the model refuse to describe a non-filing.

API: `POST /upload` (multipart `file`, returns 202 and a `doc_id`), `GET /upload/{doc_id}` (stage, message, pages),
`GET /uploads` (finished uploads, newest first, with `kept` for the bank), `DELETE /upload/{doc_id}` (403 for the bank); then `POST /chat` with `"doc_filter": ["<doc_id>"]`. Code: `ingest/upload.py`.

## Evaluation

```bash
uv run python -m eval.build_questions                 # split frozen in eval/split.json; relabeling never moves a question
uv run pytest tests/test_smoke.py -m llm -s           # 10-question smoke set, after every prompt/threshold change
for s in A B C; do uv run python -m eval.run_eval --system $s --split tune; done
uv run python -m eval.judge eval/runs/*_tune.jsonl
uv run python -m eval.stats --split tune              # tune thresholds/prompts here only
# freeze, commit, then run the report half ONCE:
for s in A B C; do uv run python -m eval.run_eval --system $s --split report; done
uv run python -m eval.run_eval --system A --split report --no-rerank     # reranker ablation
uv run python -m eval.judge eval/runs/*_report.jsonl
uv run python -m eval.judge --handcheck eval/runs/{A,B,C}_report.jsonl   # fill the `human` column
uv run python -m eval.run_eval --system C --split report --no-cache   # optional: real (uncached) latency
uv run python -m eval.stats --split report            # eval/results/results_report.md + accuracy-vs-cost chart
# fresh held-out test: 12 more filings, 24 questions, never tuned on
./scripts/fetch_fresh.sh && uv run python -m eval.build_questions   # download + parse; eval/fresh_questions.jsonl
for s in A B C; do RAG_CORPUS=fresh uv run python -m eval.run_eval --system $s --split fresh; done
# v3 held-out test: 52 more filings, 52 questions, run once for the current code and the frozen v2 and v1 (results in
# eval/results/). The one-shot script that ran it (scripts/heldout_compare.sh) is in git history, commit e409a57.
```

`RAG_CORPUS=core` restricts search and document selection to the original 20 filings (used for the tune and
report halves); `fresh` adds the 12 held-out filings of the second test; `all` is every ingested filing (84).

| System | What it does |
|---|---|
| A. Vector only | Fast path for every question |
| B. Tree only | Deep path for every question |
| C. Routed (Haiku) | Haiku router + evidence gate |

Metrics: answer accuracy (LLM judge, Sonnet 5.5, hand-checked on 20 answers), page recall@5, router accuracy,
cost per question, p50/p95 latency; every difference is reported with a paired-bootstrap 95% interval.
With ~37 reported questions the intervals are wide — treat results as a pilot.

## Results

Three versions of the system: **v1** (frozen at `53682d7`), **v2** (frozen at `e9c4f08`) and **v3** (frozen at
`656aafe`), each tuned only on the 47-question tune half. v2 adds document selection, wider retrieval (fuse 60 →
rerank 12), an answer prompt with standard metric definitions, sharper router definitions, and chunk backup on system
C's deep path. v3 adds the filing's primary financial statements to the deep path's context and prompt rules for
financial firms and liquidation value (`docs/decisions.md`).

### v3 held-out test — 52 new filings, 52 FinanceBench questions, never tuned on, each version run once

The newest and largest unseen set: v1, v2 and v3 answered the same questions over all 84 filings.

| System | Accuracy v1 → v2 → v3 | Page recall@5 v1 → v2 → v3 | Cost / question v1 → v2 → v3 |
|---|---|---|---|
| A · vector only | 34.6% → 78.8% → 78.8% | 34.6% → 73.1% → 73.1% | $0.0013 → $0.0027 → $0.0027 |
| B · tree only | 55.8% → 80.8% → **94.2%** | 57.7% → 78.8% → **92.3%** | $0.0056 → $0.0042 → $0.0048 |
| C · routed | 55.8% → **92.3%** → **92.3%** | 55.8% → 90.4% → 90.4% | $0.0055 → $0.0051 → $0.0053 |

C v3 − C v1 = +36.5 pts [+23.1, +50.0]; B v3 − B v2 = +13.5 [+5.8, +23.1] (7 questions gained, none lost); C v3 − C v2 =
0.0 [−5.8, +5.8]; C − A (v3) = +13.5 [+5.8, +23.1]. Router accuracy 100%. v3 mainly helps system B, which has no chunk
backup; C already kept the reranked chunks, which often carried the statement pages, so v3 left it level with v2.
C's four misses: Paypal working capital ($12.4B against a gold of $1.6B, an operating-items definition), a Foot Locker
proxy-vote question whose page was never retrieved, American Water Works dividends ($0.39B against $0.40B), and a
Walmart three-year EBITDA margin the model said it lacked data for.

**Read this set as a pilot, not a continuation of the tables below.** 37 of the 52 questions are FinanceBench's
"metrics-generated" calculation questions (imperative wording, answers mostly in the financial statements), so absolute
accuracy is higher than on the tune and report halves and compares only across versions. Latency columns in
`eval/results/results_v3.md` are not comparable (runs hit API rate limits and were partly cached). Nine questions have
draft lookup/analysis labels (`V3_DRAFT_LABELS`), which only affect the per-type columns, not overall accuracy.

### Fresh held-out test — 12 new filings, 24 FinanceBench questions, never tuned on, each version run once

The cleanest comparison: v1 and v2 answered the same unseen questions over a 32-filing corpus.

| System | Accuracy v1 → v2 | Page recall@5 v1 → v2 | Cost / question v1 → v2 |
|---|---|---|---|
| A · vector only | 50.0% → **62.5%** | 50.0% → 50.0% | $0.0011 → $0.0020 |
| B · tree only | 79.2% → 75.0% | 62.5% → **75.0%** | $0.0064 → **$0.0036** |
| C · routed | 70.8% → **83.3%** | 66.7% → **83.3%** | $0.0050 → **$0.0041** |

C v2 − C v1 = +12.5 pts [−4.2, +29.2]; C − A (v2) = +20.8 [+0.0, +41.7]. Router accuracy 91.7% in both. B's drop is
one question (two lost, one gained) and within noise. With 24 questions none of the v2 − v1 gaps is significant on its own;
the direction matches the report half below.

### Report half — 47 questions

v1 was the original one-shot run. v2 re-ran the same questions after tuning on the tune half only, so it is
**optimistic**: this half had been run and analysed once, and v1's error analysis suggested document selection.

| System | Accuracy v1 → v2 | Lookup v1 → v2 | Analysis v1 → v2 | Page recall@5 v1 → v2 | Cost / question v1 → v2 |
|---|---|---|---|---|---|
| A · vector only | 38.3% → 57.4% | 52.4% → 61.9% | 26.9% → 53.8% | 40.4% → 53.2% | $0.0012 → $0.0019 |
| A without reranker | 34.0% → 55.3% | 52.4% → 66.7% | 19.2% → 46.2% | 44.7% → 48.9% | $0.0013 → $0.0020 |
| B · tree only | 53.2% → 72.3% | 52.4% → 61.9% | 53.8% → 80.8% | 61.7% → 85.1% | $0.0064 → $0.0041 |
| C · routed | 53.2% → **85.1%** | 57.1% → 85.7% | 50.0% → 84.6% | 59.6% → **91.5%** | $0.0052 → $0.0045 |

Paired bootstrap, 95% CI (v2): C − A = +27.7 pts [+14.9, +40.4]; C − B = +12.8 [+4.3, +23.4]; B − A on analysis
questions = +26.9 [+7.7, +46.2]. v2 − v1: C +31.9 [+19.1, +46.8], B +19.1 [+4.3, +34.0], A +19.1 [+6.4, +31.9].
FinanceBench only (n=37): C 40.5% → 81.1%, B 43.2% → 67.6%, A 27.0% → 48.6%.

### Tune half (where all tuning happened)

v1 → v2: C 74.5% → 78.7%, B 72.3% → 76.6%, A 55.3% → 57.4%; C page recall@5 76.6% → 85.1%; C cost $0.0056 → $0.0044.
v3 (statements in context, prompt rules): C 78.7% → 83.0% (37 → 39 of 47), B 76.6% → 78.7%, C cost $0.0044 → $0.0048.
Rejected: using Sonnet 5.5 for analysis answers (no gain at about 7× the cost).

### What got worse

- **Latency.** Measured one question at a time, uncached, on 6 fresh questions: A p50 6.7s → 10.0s, C 9.5s → 11.3s.
  The time goes to longer answers (step-by-step calculations and more context: about 1.2k → 1.6k output tokens),
  reranking 3× more candidates (+~1.7s), and one extra Haiku call for document selection. (The p50/p95 columns in
  `eval/results/results_*.md` were measured with several runs sharing the GPU; use these numbers instead.)
- **Router accuracy** on the report half fell from 85.1% to 74.5% after the router definitions changed (tune half:
  78.7% → 83.0%; fresh: unchanged at 91.7%). Routing errors now cost less, because C keeps the reranked chunks on the
  deep path and the gate escalates weak fast answers.
- **System A's cost** rose (+$0.0008/q) from the larger context; B and C got cheaper because document selection
  sends one tree agent instead of three.

### Reading

Tree search wins where answers need a section that is relevant but not similar to the question: analysis questions
on the report half (+26.9 pts for B over A). Most vector-only failures are retrieval misses. In v1 the deep path's
biggest failure was searching the wrong filing; document selection now picks the gold filing first for 45/47 tune and
22/24 fresh questions. The routed system with chunk backup (C) is the best overall system at below B's cost. Remaining C
failures are mostly reasoning over evidence it already has (metric definitions, period conventions).

Across all three test sets, 19 of C's 21 failures on the tune, report and fresh sets had the gold page in the context;
the headroom is in answer reasoning (metric definitions, committing to one headline figure) and evidence completeness,
not retrieval or routing.

Full tables: `eval/results/results_{tune,report,fresh,v3}.md`, `eval/results/error_analysis_{report,fresh,v3}.md`,
`eval/results/accuracy_vs_cost_{report,fresh,v3}.png`.

**Caveats.** A pilot: 47 report questions, 24 fresh ones and 52 v3 ones give wide intervals, and repeated deep-path
runs can differ (LLM sampling). FinanceBench's gold answers also disagree with each other on some metric definitions
(quick ratio, working capital, capital intensity), which caps the reachable accuracy. The judge (Sonnet 5.5) is not yet hand-checked: fill the `human` column of `eval/handcheck.csv`
and rerun `eval.stats`. Draft labels still to review: 32 in `eval/labels_review.csv`, 9 fresh-test labels in
`eval/build_questions.py` (`FRESH_DRAFT_LABELS`, `V3_DRAFT_LABELS`), and the 20 questions in `eval/my_questions.yaml`.
Total API spend for build and the v1, v2 and v3
evaluations: about $14 (the global counter reads $14.03).

## Layout

```
ingest/   parse.py (Docling) · adapter.py (tree, block-tagged pages, bboxes, item→node) · chunk_embed.py · load.py · summarize.py · run.py · upload.py (user PDFs)
rag/      storage.py (MinIO/S3 or folder) · reply_cache.py (Redis or folder) · llm.py (cost log, spend cap) · retrieval/ (doc_select, hybrid, rerank, shortlist) · tree/ (outline, tools, agent)
          routing/ (base, haiku_router: router + gate) · generate/ (assemble, answer,
          citations) · pipeline.py
api/      FastAPI: POST /chat (SSE), GET /page/{doc}/{n}?refs=… (highlighted PNG), GET /documents, POST/GET/DELETE /upload
ui/       Streamlit chat with citation panel and PDF upload
eval/     build_questions · run_eval · judge · stats · error_analysis · questions.jsonl ·
          fresh_questions.jsonl · v3_questions.jsonl · split.json · labels_review.csv · my_questions.yaml · results/
tests/    conftest (isolated LLM fixture), adapter, outline, LLM wrapper, pipeline A/B/C with a
          scripted Claude, UI, smoke set
```

## Notes and deviations from the plan

- Claude is called through the official Anthropic SDK (Bedrock is out of scope, so LiteLLM had nothing to do).
- `chunks.refs` (Docling item refs per chunk) is added to the spec schema so fast-path answers cite blocks too.
- The adapter adds a front-matter node, nests flat `Item N.` / `Note N` runs, falls back to 5-page windows when a
  document has fewer than 3 headings, and splits leaves over 10 pages and 20k tokens into page windows.
- The outline fills its 80-line budget greedily (largest collapsed section first) rather than by whole levels.
- The keyword arm ORs content words (`websearch_to_tsquery`); `plainto_tsquery` ANDs every word and rarely matches.
- FinanceBench pages are 0-based; gold pages are stored as `evidence_page_num + 1` to match Docling.
- The tree agent sends `thinking.block_binding.prefix_mismatch_behavior: "drop_block"` (beta
  `thinking-binding-controls-2026-08-01`): the account enforces preserved-thinking checks and a mismatched block
  otherwise fails the whole document with a 400.
- Every decision taken during the build, with its cost if wrong: `docs/decisions.md`.
