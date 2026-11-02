# Graph Report - .  (2026-11-02)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 758 nodes · 1295 edges · 57 communities (46 shown, 11 thin omitted)
- Extraction: 81% EXTRACTED · 19% INFERRED · 0% AMBIGUOUS · INFERRED: 241 edges (avg confidence: 0.79)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `e409a574`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- [[_COMMUNITY_Decisions and Versions Log|Decisions and Versions Log]]
- [[_COMMUNITY_Evaluation Runner|Evaluation Runner]]
- [[_COMMUNITY_Docling Tree Adapter|Docling Tree Adapter]]
- [[_COMMUNITY_Answer Pipeline|Answer Pipeline]]
- [[_COMMUNITY_Context Assembly|Context Assembly]]
- [[_COMMUNITY_Reply Cache|Reply Cache]]
- [[_COMMUNITY_Object Storage Backends|Object Storage Backends]]
- [[_COMMUNITY_PDF Upload and Tests|PDF Upload and Tests]]
- [[_COMMUNITY_Claude Call Wrapper|Claude Call Wrapper]]
- [[_COMMUNITY_Eval Judge|Eval Judge]]
- [[_COMMUNITY_Error Analysis and Charts|Error Analysis and Charts]]
- [[_COMMUNITY_Ingest and Upload Job|Ingest and Upload Job]]
- [[_COMMUNITY_API Endpoints|API Endpoints]]
- [[_COMMUNITY_Page Images and Loading|Page Images and Loading]]
- [[_COMMUNITY_Compose Services and Migration|Compose Services and Migration]]
- [[_COMMUNITY_Question Set Builder|Question Set Builder]]
- [[_COMMUNITY_Streamlit UI|Streamlit UI]]
- [[_COMMUNITY_Hybrid Search|Hybrid Search]]
- [[_COMMUNITY_Document Loader|Document Loader]]
- [[_COMMUNITY_Tree Agent and Result Types|Tree Agent and Result Types]]
- [[_COMMUNITY_Review-Fix Regression Tests|Review-Fix Regression Tests]]
- [[_COMMUNITY_Tree Search Tools|Tree Search Tools]]
- [[_COMMUNITY_Storage Migration Tests|Storage Migration Tests]]
- [[_COMMUNITY_Claude Wrapper Tests|Claude Wrapper Tests]]
- [[_COMMUNITY_UI Tests|UI Tests]]
- [[_COMMUNITY_Chunking and Embeddings|Chunking and Embeddings]]
- [[_COMMUNITY_Test Fixtures|Test Fixtures]]
- [[_COMMUNITY_Financial Statements Injection|Financial Statements Injection]]
- [[_COMMUNITY_Docling Parse Step|Docling Parse Step]]
- [[_COMMUNITY_Statements Tests|Statements Tests]]
- [[_COMMUNITY_Central Config|Central Config]]
- [[_COMMUNITY_Held-out Compare Script|Held-out Compare Script]]
- [[_COMMUNITY_Corpus Definition|Corpus Definition]]
- [[_COMMUNITY_Package Marker|Package Marker]]
- [[_COMMUNITY_Package Marker|Package Marker]]
- [[_COMMUNITY_Package Marker|Package Marker]]
- [[_COMMUNITY_Storage Interface Notes|Storage Interface Notes]]
- [[_COMMUNITY_Storage Interface Notes|Storage Interface Notes]]
- [[_COMMUNITY_Storage Interface Notes|Storage Interface Notes]]
- [[_COMMUNITY_Package Marker|Package Marker]]
- [[_COMMUNITY_Package Marker|Package Marker]]
- [[_COMMUNITY_Package Marker|Package Marker]]
- [[_COMMUNITY_Package Marker|Package Marker]]
- [[_COMMUNITY_Package Marker|Package Marker]]
- [[_COMMUNITY_Community 55|Community 55]]
- [[_COMMUNITY_Community 56|Community 56]]

## God Nodes (most connected - your core abstractions)
1. `Store` - 30 edges
2. `System C: routed (Haiku router + gate)` - 22 edges
3. `connect()` - 21 edges
4. `v2 (frozen at e9c4f08)` - 20 edges
5. `answer()` - 16 edges
6. `docling_to_pageindex()` - 15 edges
7. `acomplete()` - 14 edges
8. `S3Store` - 13 edges
9. `tree_search()` - 13 edges
10. `run_job()` - 12 edges

## Surprising Connections (you probably didn't know these)
- `test_run_errors_count_as_incorrect()` --calls--> `summarize()`  [INFERRED]
  tests/test_review_fixes.py → eval/stats.py
- `health()` --calls--> `connect()`  [INFERRED]
  api/main.py → rag/db.py
- `documents()` --calls--> `connect()`  [INFERRED]
  api/main.py → rag/db.py
- `ingest()` --calls--> `Store`  [INFERRED]
  ingest/run.py → rag/storage.py
- `UploadError` --uses--> `NotFound`  [INFERRED]
  ingest/upload.py → rag/storage.py

## Hyperedges (group relationships)
- **System C routed pipeline components** — readme_system_c, readme_document_selection, readme_router, readme_evidence_gate, readme_fast_path, readme_deep_path, readme_chunk_backup [EXTRACTED 1.00]
- **Docker compose infrastructure: Postgres, MinIO, Redis** — docker_compose_db_service, docker_compose_minio_service, docker_compose_redis_service, readme_postgres_pgvector, readme_minio_object_storage, readme_redis_reply_cache [EXTRACTED 1.00]
- **v3 held-out comparison of v1, v2, v3 on the same 52 questions** — readme_version_v1, readme_version_v2, readme_version_v3, readme_split_v3, results_results_v3, results_error_analysis_v3 [EXTRACTED 1.00]

## Communities (57 total, 11 thin omitted)

### Community 0 - "Decisions and Versions Log"
Cohesion: 0.06
Nodes (86): docs/decisions.md (build decisions and review outcomes), Answer prompt v2 (direct answer first, standard metric definitions), Ruling: Anthropic SDK instead of LiteLLM, Final review (opus reviewer: 0 Critical, 5 Important, 16 Minor), Answer-prompt rules for financial firms and liquidation value, FinanceBench gold metric-definition disagreement, Rejected: Sonnet 5.5 for analysis answers, Ruling: drop_block for preserved-thinking 400s (+78 more)

### Community 1 - "Evaluation Runner"
Cohesion: 0.07
Nodes (35): Ponytail cleanup pass (2026-11-02), generate(), Answer generation (spec prompt). Same model and prompt for every system., rewrite(), Protocol, answer(), deep_path(), hint_pages() (+27 more)

### Community 2 - "Docling Tree Adapter"
Cohesion: 0.06
Nodes (39): docker-compose.yml (local service stack), db service (pgvector/pgvector:pg17, host port 5433), minio service (S3 :9100, console :9101), redis service (AOF, noeviction, host port 6380), Migration out of data/ into MinIO and Redis, Neutral description prompt for uploads, git_commit(), main() (+31 more)

### Community 3 - "Answer Pipeline"
Cohesion: 0.07
Nodes (22): ABC, cache(), FileCache, migrate(), Cache of Claude replies, keyed by the request hash (rag/llm.py): a replayed requ, The configured backend (one per process)., The configured backend (one per process)., Forget the cached backend (tests change the configuration). (+14 more)

### Community 4 - "Context Assembly"
Cohesion: 0.08
Nodes (33): chunk_document(), _chunker(), embed_passages(), embed_query(), embedder(), HybridChunker (embedding model's tokenizer) + bge-small-en-v1.5 embeddings, link, Chunks with contextualized text, the tree node of their first item, and their pa, apply_schema() (+25 more)

### Community 5 - "Reply Cache"
Cohesion: 0.09
Nodes (32): acomplete(), _cache_get(), _cache_put(), _call_api(), complete(), _key(), LLMResult, LLMUnavailable (+24 more)

### Community 6 - "Object Storage Backends"
Cohesion: 0.11
Nodes (9): local_copy(), LocalStore, _missing(), NotFound, The ETag, which is the content MD5 for the single-part objects put_file writes., No object under that key., Upload many files at once (a filing has hundreds of page images)., Upload many files at once (a filing has hundreds of page images). (+1 more)

### Community 7 - "PDF Upload and Tests"
Cohesion: 0.1
Nodes (27): doc_title(), Load one document into Postgres: one transaction per document, delete-then-inser, ('AMD 2022 10-K', '10-K') from 'AMD_2022_10K'; ('Pfizer 2023Q2 10-Q', '10-Q') fr, update_tree(), clean_summary(), fallback_description(), has_body(), _page_markdown() (+19 more)

### Community 8 - "Claude Call Wrapper"
Cohesion: 0.12
Nodes (28): docling_to_pageindex(), nest_numbered(), page_map(), DoclingDocument -> PageIndex-format tree, block-tagged page text, block boxes, i, Within any sibling list holding at least two 'Item N.' (then 'Note N') headings,, Item ref -> page. Real pages where Docling records them (PDF, images);     virtu, Tree, block-tagged page text, block boxes and an item->node map from one Docling, _span_end() (+20 more)

### Community 9 - "Eval Judge"
Cohesion: 0.13
Nodes (23): category(), main(), Failure categories per system on a split, plus ~5 examples each, and a by-source, _chart(), comparisons(), fmt(), handcheck_agreement(), is_correct() (+15 more)

### Community 10 - "Error Analysis and Charts"
Cohesion: 0.1
Nodes (20): _active_jobs(), ChatRequest, delete_upload(), documents(), health(), limit_upload_size(), FastAPI service: POST /chat (SSE), page images with block highlights, documents., Accept a PDF, validate it, and start indexing in the background. Poll GET /uploa (+12 more)

### Community 11 - "Ingest and Upload Job"
Cohesion: 0.15
Nodes (15): pdf_key(), make_pdf(), post(), PDF upload: validation, status files, the indexing job, the API endpoints, and i, The job writes `ready` just before its process exits; removing the document in t, Uploads go to a temporary local store and log folder; no database, MinIO or mode, sandbox(), test_delete_removes_an_upload_and_never_a_corpus_document() (+7 more)

### Community 12 - "API Endpoints"
Cohesion: 0.15
Nodes (18): ingest(), Ingest parsed filings into Postgres; optionally write Haiku node summaries., clean_title(), delete_index(), delete_upload(), has_text_layer(), is_upload_id(), User-uploaded PDFs: validation, status files, the indexing job and cleanup.  The (+10 more)

### Community 13 - "Page Images and Loading"
Cohesion: 0.13
Nodes (13): load_questions(), _reply(), Regression tests for the final review's Important findings (written before the f, test_cache_read_can_be_disabled(), test_judge_failure_is_none_not_incorrect(), test_judge_gets_room_to_think(), test_judge_handles_fresh_questions(), test_run_errors_count_as_incorrect() (+5 more)

### Community 14 - "Compose Services and Migration"
Cohesion: 0.11
Nodes (10): page_image(), Page PNG; with ?refs=... the cited blocks are outlined (bbox overlay via Pillow), Page PNG; with ?refs=... the cited blocks are outlined (bbox overlay via Pillow), load_document(), page_key(), pages_prefix(), File storage for everything that is not in Postgres: source PDFs, Docling's pars, Forget the cached backend (tests change the configuration). (+2 more)

### Community 15 - "Question Set Builder"
Cohesion: 0.12
Nodes (16): Ask about your own PDF, code:bash (cp .env.example .env              # add ANTHROPIC_API_KEY), code:bash (uv run python -m eval.build_questions                 # spli), code:block3 (ingest/   parse.py (Docling) · adapter.py (tree, block-tagge), Evaluation, Fresh held-out test — 12 new filings, 24 FinanceBench questions, never tuned on, each version run once, Layout, Notes and deviations from the plan (+8 more)

### Community 16 - "Streamlit UI"
Cohesion: 0.19
Nodes (16): apply_review(), build(), build_fresh(), _build_heldout(), build_v3(), fb_label(), _frozen(), load_financebench() (+8 more)

### Community 17 - "Hybrid Search"
Cohesion: 0.16
Nodes (10): add_upload(), discard(), Streamlit chat over the filings, with cited pages and highlighted blocks.      u, Poll an indexing job until it ends (about a minute per 50 pages) and show its pr, Poll an indexing job until it ends (about a minute per 50 pages) and show its pr, Remove a failed upload's leftover status file and log from the server., Remove a failed upload's leftover status file and log from the server., remember_uploads() (+2 more)

### Community 18 - "Document Loader"
Cohesion: 0.21
Nodes (13): big_tree(), node(), Like a real 10-K: one PART has many direct children, so no whole level fits the, test_heading_path_by_node_and_page(), test_outline_respects_line_budget_and_expands_biggest_first(), test_small_tree_shown_whole(), wide_tree(), find_node() (+5 more)

### Community 19 - "Tree Agent and Result Types"
Cohesion: 0.21
Nodes (13): Evidence, One retrieved passage: a chunk (fast path) or a page/section read by the tree ag, _agent_backend(), test_agent_explicit_empty_evidence_adds_no_pages(), test_agent_survives_non_list_evidence(), test_agent_unparseable_reply_falls_back_to_pages_read(), _conversation(), Tree-search agent: one per shortlisted document, a hand-written tool loop with a (+5 more)

### Community 20 - "Review-Fix Regression Tests"
Cohesion: 0.33
Nodes (10): fake_claude(), A scripted stand-in for Claude so the whole pipeline runs without network or spe, _need_amd(), End-to-end plumbing of systems A, B, C on the real database with a scripted Clau, run(), test_follow_up_is_rewritten_and_cost_tracked(), test_system_a_fast_path_cites_retrieved_block(), test_system_b_tree_path_reads_pages() (+2 more)

### Community 21 - "Tree Search Tools"
Cohesion: 0.17
Nodes (11): A: 11 failures, A-v1: 34 failures, A-v2: 11 failures, Accuracy by question source, B: 3 failures, B-v1: 23 failures, B-v2: 10 failures, C: 4 failures (+3 more)

### Community 22 - "Storage Migration Tests"
Cohesion: 0.3
Nodes (11): _run_tool(), _check(), get_document_structure(), get_page_content(), page_markdown(), parse_pages(), PageIndex's tool contract over Postgres. Read-only, scoped to the shortlist on t, The trimmed outline of a document, or of one section's children. (+3 more)

### Community 23 - "Claude Wrapper Tests"
Cohesion: 0.24
Nodes (9): complete(), LLM wrapper: cache, cost log, spend cap, JSON parsing (fake backend; no network), A scripted reply cached under a request must not be replayed once the real API i, A scripted reply cached under a request must not be replayed once the real API i, test_cache_and_cost_log(), test_cache_prompt_sets_top_level_cache_control(), test_drop_mismatched_thinking_uses_binding_beta(), test_fake_replies_never_served_to_real_backend() (+1 more)

### Community 24 - "UI Tests"
Cohesion: 0.18
Nodes (10): A: 20 failures, A-norerank: 21 failures, A-norerank-v1: 31 failures, A-v1: 29 failures, Accuracy by question source, B: 13 failures, B-v1: 22 failures, C: 7 failures (+2 more)

### Community 25 - "Chunking and Embeddings"
Cohesion: 0.22
Nodes (7): Headless UI check (Streamlit AppTest) against a running API. Skipped unless RAG_, A PDF with no text layer fails with a clear message and leaves nothing behind on, A tiny valid one-page PDF with a text layer (no external files)., Whole upload flow through the UI: upload -> indexed -> auto-pinned -> a question, test_failed_upload_shows_the_reason_and_is_discarded(), test_upload_a_pdf_pin_ask_and_remove(), text_pdf()

### Community 26 - "Test Fixtures"
Cohesion: 0.31
Nodes (10): The configured backend (one per process)., The configured backend (one per process)., Store, put_pdf(), Put a PDF into the store; returns its key., run_job_with(), test_job_scanned_pdf_fails_with_a_clear_message_and_leaves_nothing_indexed(), test_job_success() (+2 more)

### Community 27 - "Financial Statements Injection"
Cohesion: 0.22
Nodes (8): Build decisions and review outcomes, Files and cache out of data/ (2026-11-02), PDF upload (2026-11-02), Ponytail pass (2026-11-02), Ponytail pass 3 and one-command start, v2 — "improve all the metrics" (2026-11-01/02), v3 (2026-11-02): why it exists, what changed, how it is tested, v3 held-out result (2026-11-02, 52 unused filings, one question each, RAG_CORPUS=all)

### Community 28 - "Docling Parse Step"
Cohesion: 0.22
Nodes (8): A: 9 failures, A-v1: 12 failures, Accuracy by question source, B: 6 failures, B-v1: 5 failures, C: 4 failures, C-v1: 7 failures, Error analysis — fresh split

### Community 29 - "Statements Tests"
Cohesion: 0.32
Nodes (7): grade(), handcheck(), judge_run(), latest_rows(), LLM judge against the gold answer; writes eval/runs/<run>.judged.jsonl. Hand-che, (correct, reason, cost). None = the judge failed (truncated or unparseable reply, CSV of n judged answers for a human to grade; agreement is computed by eval.stat

### Community 30 - "Central Config"
Cohesion: 0.33
Nodes (6): load_tree(), KeyError, The primary financial statements of a filing, found by section title, as extra e, First tree section of each kind (income, balance sheet, cash flows) whose title, statement_evidence(), statement_pages()

### Community 31 - "Held-out Compare Script"
Cohesion: 0.29
Nodes (6): isolated_llm(), local_store(), private_reply_cache(), A temporary folder as the object store, so a test never touches MinIO or the rea, Every test gets its own empty file cache, so none reads or fills the real Redis, Fresh call log, cache and spend total; restores the real backend afterwards.

### Community 32 - "Corpus Definition"
Cohesion: 0.4
Nodes (5): build_converter(), parse_all(), parse_one(), Parse one PDF with Docling (settings from the spec) -> parsed JSON + page images, Docling parsing (once per filing)

### Community 33 - "Package Marker"
Cohesion: 0.4
Nodes (5): The PDF was refused; the message is safe to show to the user., Page count of a readable, unencrypted PDF within the page limit; UploadError oth, UploadError, validate_pdf(), ValueError

### Community 34 - "Package Marker"
Cohesion: 0.67
Nodes (3): _node(), Statement pages are found by section title: the statements themselves, not notes, test_statement_pages_picks_the_statements_not_their_analysis()

## Knowledge Gaps
- **209 isolated node(s):** `Central settings: paths, models, thresholds, budgets. Values come from .env when`, `Streamlit chat over the filings, with cited pages and highlighted blocks.      u`, `Remove a failed upload's leftover status file and log from the server.`, `Ingest parsed filings into Postgres; optionally write Haiku node summaries.`, `User-uploaded PDFs: validation, status files, the indexing job and cleanup.  The` (+204 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **11 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Store` connect `Test Fixtures` to `Corpus Definition`, `Answer Pipeline`, `Object Storage Backends`, `Claude Call Wrapper`, `Error Analysis and Charts`, `Ingest and Upload Job`, `API Endpoints`, `Compose Services and Migration`, `Streamlit UI`?**
  _High betweenness centrality (0.167) - this node is a cross-community bridge._
- **Why does `connect()` connect `Context Assembly` to `Docling Tree Adapter`, `PDF Upload and Tests`, `Error Analysis and Charts`, `API Endpoints`, `Compose Services and Migration`, `Tree Agent and Result Types`, `Review-Fix Regression Tests`, `Storage Migration Tests`, `Central Config`?**
  _High betweenness centrality (0.160) - this node is a cross-community bridge._
- **Why does `test_job_summary_failure_is_a_warning_not_a_failure()` connect `Test Fixtures` to `Ingest and Upload Job`, `Reply Cache`?**
  _High betweenness centrality (0.069) - this node is a cross-community bridge._
- **Are the 20 inferred relationships involving `Store` (e.g. with `ingest()` and `read_status()`) actually correct?**
  _`Store` has 20 INFERRED edges - model-reasoned connections that need verification._
- **Are the 2 inferred relationships involving `System C: routed (Haiku router + gate)` (e.g. with `pipeline.py` and `System D: routed (Jev router + gate)`) actually correct?**
  _`System C: routed (Haiku router + gate)` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Are the 19 inferred relationships involving `connect()` (e.g. with `delete_index()` and `_page_markdown()`) actually correct?**
  _`connect()` has 19 INFERRED edges - model-reasoned connections that need verification._
- **Are the 3 inferred relationships involving `v2 (frozen at e9c4f08)` (e.g. with `tune split, A: 57.4%, $0.0020/q` and `tune split, B: 76.6%, $0.0039/q`) actually correct?**
  _`v2 (frozen at e9c4f08)` has 3 INFERRED edges - model-reasoned connections that need verification._