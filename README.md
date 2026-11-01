# RAG over long PDFs with Docling + PageIndex

Question answering over 20 long FinanceBench filings (2,720 pages) with page- and block-level citations,
and an evaluation of when PageIndex-style tree search beats hybrid vector search, and at what cost.

Each filing is parsed once with Docling. One adapter turns the parsed document into everything both indexes need,
so chunks, tree sections, pages and bounding boxes share one ID space:

- **Fast path** — hybrid search (pgvector HNSW + Postgres full-text, fused with RRF) → bge-reranker → evidence gate.
- **Deep path** — shortlist the top 3 documents → one tree-search agent per document, in parallel, navigating a
  PageIndex-format tree with two read-only tools (`get_document_structure`, `get_page_content`).
- **Router** — Claude Haiku 5.5 classifier (Jev pluggable) picks the path; fast answers without enough evidence escalate.
- **Answers** cite `<cite doc page block/>`; a code check confirms every cited block was retrieved; the UI draws the
  cited block's bounding box on the page image.

## Quick start

```bash
cp .env.example .env              # add ANTHROPIC_API_KEY
uv sync
docker compose up -d db           # Postgres 17 + pgvector on 127.0.0.1:5433

# one-time ingestion (≈40 min parse on an M2 Pro; PDFs + FinanceBench metadata go in data/)
uv run python -m ingest.parse --all                 # Docling → data/parsed/*.json + data/pages/*/*.png
uv run python -m ingest.run --all                   # adapter → chunks → bge-small embeddings → Postgres
uv run python -m ingest.run --all --skip-load --summarize   # Haiku node summaries + descriptions (≈$1)

./scripts/demo.sh                 # API on :8000 + Streamlit UI
```

No API key yet? `RAG_FAKE_LLM=1` swaps Claude for a scripted stand-in so the API, UI and eval plumbing run offline.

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
```

| System | What it does |
|---|---|
| A. Vector only | Fast path for every question |
| B. Tree only | Deep path for every question |
| C. Routed (Haiku) | Router + evidence gate from `ROUTER_BACKEND` / `GATE_BACKEND` (default `haiku`) |
| D. Routed (Jev) | Jev router + Jev gate — registered only when `typesafe-sdk` and `TYPESAFE_API_KEY` are present (`uv sync --extra jev`) |

Metrics: answer accuracy (LLM judge, Sonnet 5.5, hand-checked on 20 answers), page recall@5, router accuracy,
cost per question, p50/p95 latency; every difference is reported with a paired-bootstrap 95% interval.
With ~37 reported questions the intervals are wide — treat results as a pilot.

## Layout

```
ingest/   parse.py (Docling) · adapter.py (tree, block-tagged pages, bboxes, item→node) · chunk_embed.py · load.py · summarize.py · run.py
rag/      llm.py (cache, cost log, spend cap) · retrieval/ (hybrid, rerank, shortlist) · tree/ (outline, tools, agent)
          routing/ (Haiku router + gate, Jev router + gate) · generate/ (assemble, answer, citations) · pipeline.py
api/      FastAPI: POST /chat (SSE), GET /page/{doc}/{n}?refs=… (highlighted PNG), GET /blocks/{doc}?ref=…
ui/       Streamlit chat with citation panel
eval/     build_questions · run_eval · judge · stats · questions.jsonl · labels_review.csv · my_questions.yaml
tests/    adapter, outline, LLM wrapper, Jev router (fake client), pipeline A/B/C with a scripted Claude, UI, smoke set
```

## Notes and deviations from the plan

- Claude is called through the official Anthropic SDK (Bedrock is out of scope, so LiteLLM had nothing to do).
- `chunks.refs` (Docling item refs per chunk) is added to the spec schema so fast-path answers cite blocks too.
- The adapter adds a front-matter node, nests flat `Item N.` / `Note N` runs, falls back to 5-page windows when a
  document has fewer than 3 headings, and splits leaves over 10 pages and 20k tokens into page windows.
- The outline fills its 80-line budget greedily (largest collapsed section first) rather than by whole levels.
- The keyword arm ORs content words (`websearch_to_tsquery`); `plainto_tsquery` ANDs every word and rarely matches.
- FinanceBench pages are 0-based; gold pages are stored as `evidence_page_num + 1` to match Docling.
