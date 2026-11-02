# Graph Report - .  (2026-11-02)

## Corpus Check
- Corpus is ~47,242 words - fits in a single context window. You may not need a graph.

## Summary
- 712 nodes · 1313 edges · 48 communities (42 shown, 6 thin omitted)
- Extraction: 78% EXTRACTED · 22% INFERRED · 0% AMBIGUOUS · INFERRED: 284 edges (avg confidence: 0.77)
- Token cost: 156,150 input · 0 output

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
- [[_COMMUNITY_Storage Interface Notes|Storage Interface Notes]]
- [[_COMMUNITY_Storage Interface Notes|Storage Interface Notes]]
- [[_COMMUNITY_Storage Interface Notes|Storage Interface Notes]]

## God Nodes (most connected - your core abstractions)
1. `Store` - 34 edges
2. `System C: routed (Haiku router + gate)` - 22 edges
3. `connect()` - 21 edges
4. `v2 (frozen at e9c4f08)` - 20 edges
5. `docling_to_pageindex()` - 15 edges
6. `answer()` - 14 edges
7. `JevRouter` - 14 edges
8. `JevGate` - 14 edges
9. `acomplete()` - 13 edges
10. `S3Store` - 13 edges

## Surprising Connections (you probably didn't know these)
- `test_pipeline_reloads_doc_metadata_when_a_named_document_is_new()` --calls--> `DocHit`  [INFERRED]
  tests/test_upload.py → rag/routing/base.py
- `test_run_errors_count_as_incorrect()` --calls--> `summarize()`  [INFERRED]
  tests/test_review_fixes.py → eval/stats.py
- `documents()` --calls--> `connect()`  [INFERRED]
  api/main.py → rag/db.py
- `move_one()` --calls--> `Store`  [INFERRED]
  ingest/migrate_storage.py → rag/storage.py
- `ingest()` --calls--> `Store`  [INFERRED]
  ingest/run.py → rag/storage.py

## Hyperedges (group relationships)
- **System C routed pipeline components** — readme_system_c, readme_document_selection, readme_router, readme_evidence_gate, readme_fast_path, readme_deep_path, readme_chunk_backup [EXTRACTED 1.00]
- **Docker compose infrastructure: Postgres, MinIO, Redis** — docker_compose_db_service, docker_compose_minio_service, docker_compose_redis_service, readme_postgres_pgvector, readme_minio_object_storage, readme_redis_reply_cache [EXTRACTED 1.00]
- **v3 held-out comparison of v1, v2, v3 on the same 52 questions** — readme_version_v1, readme_version_v2, readme_version_v3, readme_split_v3, results_results_v3, results_error_analysis_v3 [EXTRACTED 1.00]

## Communities (48 total, 6 thin omitted)

### Community 0 - "Decisions and Versions Log"
Cohesion: 0.06
Nodes (84): docs/decisions.md (build decisions and review outcomes), Answer prompt v2 (direct answer first, standard metric definitions), Ruling: Anthropic SDK instead of LiteLLM, Final review (opus reviewer: 0 Critical, 5 Important, 16 Minor), Answer-prompt rules for financial firms and liquidation value, FinanceBench gold metric-definition disagreement, Rejected: Sonnet 5.5 for analysis answers, Ruling: drop_block for preserved-thinking 400s (+76 more)

### Community 1 - "Evaluation Runner"
Cohesion: 0.07
Nodes (40): health(), Ponytail cleanup pass (2026-11-02), git_commit(), main(), Run one system over a split; one JSONL row per question (resumable).      python, run(), run_name(), Protocol (+32 more)

### Community 2 - "Docling Tree Adapter"
Cohesion: 0.07
Nodes (47): docling_to_pageindex(), nest_numbered(), page_map(), DoclingDocument -> PageIndex-format tree, block-tagged page text, block boxes, i, Within any sibling list holding at least two 'Item N.' (then 'Note N') headings,, Item ref -> page. Real pages where Docling records them (PDF, images);     virtu, Tree, block-tagged page text, block boxes and an item->node map from one Docling, _span_end() (+39 more)

### Community 3 - "Answer Pipeline"
Cohesion: 0.07
Nodes (38): generate(), Answer generation (spec prompt). Same model and prompt for every system., rewrite(), answer(), deep_path(), hint_pages(), interleave(), One interface for every system: answer(question, history, doc_filter, system) -> (+30 more)

### Community 4 - "Context Assembly"
Cohesion: 0.07
Nodes (39): Neutral description prompt for uploads, assemble(), blocks_of(), hits_to_evidence(), page_blocks(), Context assembly: chunk hits -> block evidence; dedupe, budget in rank order, or, {(doc, page): {block ref: text}} for the requested pages., Render each chunk as the block-tagged Docling items it was built from (keeps blo (+31 more)

### Community 5 - "Reply Cache"
Cohesion: 0.07
Nodes (19): ABC, cache(), FileCache, migrate(), Cache of Claude replies, keyed by the request hash (rag/llm.py): a replayed requ, The configured backend (one per process)., Forget the cached backend (tests change the configuration)., Copy every file of the old cache into Redis, check each value reads back identic (+11 more)

### Community 6 - "Object Storage Backends"
Cohesion: 0.11
Nodes (8): local_copy(), LocalStore, _missing(), NotFound, The ETag, which is the content MD5 for the single-part objects put_file writes., No object under that key., Upload many files at once (a filing has hundreds of page images)., S3Store

### Community 7 - "PDF Upload and Tests"
Cohesion: 0.12
Nodes (23): pdf_key(), make_pdf(), post(), put_pdf(), PDF upload: validation, status files, the indexing job, the API endpoints, and i, The job writes `ready` just before its process exits; removing the document in t, Uploads go to a temporary local store and log folder; no database, MinIO or mode, Put a PDF into the store; returns its key. (+15 more)

### Community 8 - "Claude Call Wrapper"
Cohesion: 0.11
Nodes (26): acomplete(), _cache_get(), _cache_put(), _call_api(), complete(), _key(), LLMResult, LLMUnavailable (+18 more)

### Community 9 - "Eval Judge"
Cohesion: 0.1
Nodes (21): load_questions(), grade(), handcheck(), judge_run(), latest_rows(), LLM judge against the gold answer; writes eval/runs/<run>.judged.jsonl. Hand-che, (correct, reason, cost). None = the judge failed (truncated or unparseable reply, CSV of n judged answers for a human to grade; agreement is computed by eval.stat (+13 more)

### Community 10 - "Error Analysis and Charts"
Cohesion: 0.13
Nodes (23): category(), main(), Failure categories per system on a split, plus ~5 examples each, and a by-source, _chart(), comparisons(), fmt(), handcheck_agreement(), is_correct() (+15 more)

### Community 11 - "Ingest and Upload Job"
Cohesion: 0.12
Nodes (23): ingest(), Ingest parsed filings into Postgres; optionally write Haiku node summaries., clean_title(), delete_index(), delete_upload(), has_text_layer(), is_upload_id(), User-uploaded PDFs: validation, status files, the indexing job and cleanup.  The (+15 more)

### Community 12 - "API Endpoints"
Cohesion: 0.14
Nodes (15): _active_jobs(), ChatRequest, delete_upload(), documents(), limit_upload_size(), FastAPI service: POST /chat (SSE), page images with block highlights, documents., Accept a PDF, validate it, and start indexing in the background. Poll GET /uploa, Remove an uploaded document (index, PDF and page images). Refused while it is st (+7 more)

### Community 13 - "Page Images and Loading"
Cohesion: 0.12
Nodes (8): page_image(), Page PNG; with ?refs=... the cited blocks are outlined (bbox overlay via Pillow), load_document(), page_key(), pages_prefix(), File storage for everything that is not in Postgres: source PDFs, Docling's pars, Forget the cached backend (tests change the configuration)., reset()

### Community 14 - "Compose Services and Migration"
Cohesion: 0.17
Nodes (15): docker-compose.yml (local service stack), db service (pgvector/pgvector:pg17, host port 5433), minio service (S3 :9100, console :9101), redis service (AOF, noeviction, host port 6380), Migration out of data/ into MinIO and Redis, file_md5(), main(), move_one() (+7 more)

### Community 15 - "Question Set Builder"
Cohesion: 0.21
Nodes (15): apply_review(), build(), build_fresh(), _build_heldout(), build_v3(), fb_label(), _frozen(), load_financebench() (+7 more)

### Community 16 - "Streamlit UI"
Cohesion: 0.16
Nodes (9): add_upload(), discard(), Streamlit chat over the filings, with cited pages and highlighted blocks.      u, Keep the upload ids in the page URL so a browser reload finds the documents agai, Poll an indexing job until it ends (about a minute per 50 pages) and show its pr, Remove a failed upload's leftover status file and log from the server., remember_uploads(), track() (+1 more)

### Community 17 - "Hybrid Search"
Cohesion: 0.18
Nodes (13): Hit, hybrid_search(), _or_query(), prepare(), Hybrid search: top-50 by vector distance + top-50 by keyword rank, fused with RR, Keyword arm: OR the content words so long questions still match (plainto_tsquery, HNSW returns at most ef_search rows (pgvector default 40); the vector arm needs, test_deep_path_survives_one_failing_agent() (+5 more)

### Community 18 - "Document Loader"
Cohesion: 0.19
Nodes (11): doc_title(), load_tree(), Load one document into Postgres: one transaction per document, delete-then-inser, ('AMD 2022 10-K', '10-K') from 'AMD_2022_10K'; ('Pfizer 2023Q2 10-Q', '10-Q') fr, update_tree(), KeyError, apply_schema(), connect() (+3 more)

### Community 19 - "Tree Agent and Result Types"
Cohesion: 0.22
Nodes (11): AnswerResult, Evidence, Shared result types. Every system returns an AnswerResult; only retrieval differ, One retrieved passage: a chunk (fast path) or a page/section read by the tree ag, _conversation(), Tree-search agent: one per shortlisted document, a hand-written tool loop with a, Turn the agent's {block, page, why} list into page evidence (full block-tagged p, _resolve() (+3 more)

### Community 20 - "Review-Fix Regression Tests"
Cohesion: 0.21
Nodes (7): _agent_backend(), Regression tests for the final review's Important findings (written before the f, test_agent_explicit_empty_evidence_adds_no_pages(), test_agent_survives_non_list_evidence(), test_agent_unparseable_reply_falls_back_to_pages_read(), test_run_errors_count_as_incorrect(), test_system_c_uses_configured_backends()

### Community 21 - "Tree Search Tools"
Cohesion: 0.33
Nodes (10): _check(), get_document_structure(), get_page_content(), page_markdown(), parse_pages(), PageIndex's tool contract over Postgres. Read-only, scoped to the shortlist on t, The trimmed outline of a document, or of one section's children., 41-43' / '41,43' / '41' -> [41, 42, 43]; at most max_pages. (+2 more)

### Community 22 - "Storage Migration Tests"
Cohesion: 0.36
Nodes (8): The configured backend (one per process)., Store, Moving an earlier build's files from data/ into object storage: verified, one at, run(), test_a_failed_verification_keeps_the_local_file(), test_files_are_moved_verified_and_deleted_locally(), test_keep_and_dry_run_leave_the_local_files(), test_rerun_after_an_interruption_finishes_without_reuploading()

### Community 23 - "Claude Wrapper Tests"
Cohesion: 0.2
Nodes (3): LLM wrapper: cache, cost log, spend cap, JSON parsing (fake backend; no network), A scripted reply cached under a request must not be replayed once the real API i, test_fake_replies_never_served_to_real_backend()

### Community 24 - "UI Tests"
Cohesion: 0.22
Nodes (7): Headless UI check (Streamlit AppTest) against a running API. Skipped unless RAG_, A PDF with no text layer fails with a clear message and leaves nothing behind on, A tiny valid one-page PDF with a text layer (no external files)., Whole upload flow through the UI: upload -> indexed -> auto-pinned -> a question, test_failed_upload_shows_the_reason_and_is_discarded(), test_upload_a_pdf_pin_ask_and_remove(), text_pdf()

### Community 25 - "Chunking and Embeddings"
Cohesion: 0.36
Nodes (7): chunk_document(), _chunker(), embed_passages(), embed_query(), embedder(), HybridChunker (embedding model's tokenizer) + bge-small-en-v1.5 embeddings, link, Chunks with contextualized text, the tree node of their first item, and their pa

### Community 26 - "Test Fixtures"
Cohesion: 0.29
Nodes (6): isolated_llm(), local_store(), private_reply_cache(), A temporary folder as the object store, so a test never touches MinIO or the rea, Every test gets its own empty file cache, so none reads or fills the real Redis, Fresh call log, cache and spend total; restores the real backend afterwards.

### Community 27 - "Financial Statements Injection"
Cohesion: 0.5
Nodes (4): The primary financial statements of a filing, found by section title, as extra e, First tree section of each kind (income, balance sheet, cash flows) whose title, statement_evidence(), statement_pages()

### Community 28 - "Docling Parse Step"
Cohesion: 0.5
Nodes (4): build_converter(), parse_all(), parse_one(), Parse one PDF with Docling (settings from the spec) -> parsed JSON + page images

### Community 29 - "Statements Tests"
Cohesion: 0.67
Nodes (3): _node(), Statement pages are found by section title: the statements themselves, not notes, test_statement_pages_picks_the_statements_not_their_analysis()

## Knowledge Gaps
- **145 isolated node(s):** `Central settings: paths, models, thresholds, budgets. Values come from .env when`, `Streamlit chat over the filings, with cited pages and highlighted blocks.      u`, `Keep the upload ids in the page URL so a browser reload finds the documents agai`, `Poll an indexing job until it ends (about a minute per 50 pages) and show its pr`, `Remove a failed upload's leftover status file and log from the server.` (+140 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Store` connect `Storage Migration Tests` to `Docling Tree Adapter`, `Reply Cache`, `Object Storage Backends`, `PDF Upload and Tests`, `Ingest and Upload Job`, `API Endpoints`, `Page Images and Loading`, `Compose Services and Migration`, `Docling Parse Step`?**
  _High betweenness centrality (0.206) - this node is a cross-community bridge._
- **Why does `connect()` connect `Document Loader` to `Evaluation Runner`, `Docling Tree Adapter`, `Answer Pipeline`, `Context Assembly`, `Ingest and Upload Job`, `API Endpoints`, `Page Images and Loading`, `Hybrid Search`, `Tree Agent and Result Types`, `Tree Search Tools`?**
  _High betweenness centrality (0.198) - this node is a cross-community bridge._
- **Why does `load_questions()` connect `Eval Judge` to `Evaluation Runner`, `Error Analysis and Charts`, `Answer Pipeline`, `Question Set Builder`?**
  _High betweenness centrality (0.076) - this node is a cross-community bridge._
- **Are the 25 inferred relationships involving `Store` (e.g. with `move_one()` and `ingest()`) actually correct?**
  _`Store` has 25 INFERRED edges - model-reasoned connections that need verification._
- **Are the 2 inferred relationships involving `System C: routed (Haiku router + gate)` (e.g. with `System D: routed (Jev router + gate)` and `pipeline.py`) actually correct?**
  _`System C: routed (Haiku router + gate)` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Are the 19 inferred relationships involving `connect()` (e.g. with `delete_index()` and `_page_markdown()`) actually correct?**
  _`connect()` has 19 INFERRED edges - model-reasoned connections that need verification._
- **Are the 3 inferred relationships involving `v2 (frozen at e9c4f08)` (e.g. with `tune split, A: 57.4%, $0.0020/q` and `tune split, B: 76.6%, $0.0039/q`) actually correct?**
  _`v2 (frozen at e9c4f08)` has 3 INFERRED edges - model-reasoned connections that need verification._