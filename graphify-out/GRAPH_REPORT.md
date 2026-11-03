# Graph Report - Docling-PageIndex-RAG  (2026-11-03)

## Corpus Check
- 76 files · ~47,999 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 872 nodes · 1433 edges · 64 communities (51 shown, 13 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 250 edges (avg confidence: 0.79)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `4d6e5c3e`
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
- [[_COMMUNITY_Community 18|Community 18]]
- [[_COMMUNITY_Community 19|Community 19]]
- [[_COMMUNITY_Review-Fix Regression Tests|Review-Fix Regression Tests]]
- [[_COMMUNITY_Tree Search Tools|Tree Search Tools]]
- [[_COMMUNITY_Community 22|Community 22]]
- [[_COMMUNITY_Claude Wrapper Tests|Claude Wrapper Tests]]
- [[_COMMUNITY_UI Tests|UI Tests]]
- [[_COMMUNITY_Chunking and Embeddings|Chunking and Embeddings]]
- [[_COMMUNITY_Test Fixtures|Test Fixtures]]
- [[_COMMUNITY_Financial Statements Injection|Financial Statements Injection]]
- [[_COMMUNITY_Docling Parse Step|Docling Parse Step]]
- [[_COMMUNITY_Statements Tests|Statements Tests]]
- [[_COMMUNITY_Community 30|Community 30]]
- [[_COMMUNITY_Held-out Compare Script|Held-out Compare Script]]
- [[_COMMUNITY_Corpus Definition|Corpus Definition]]
- [[_COMMUNITY_Community 33|Community 33]]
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
- [[_COMMUNITY_Community 57|Community 57]]
- [[_COMMUNITY_Community 58|Community 58]]
- [[_COMMUNITY_Community 59|Community 59]]
- [[_COMMUNITY_Community 60|Community 60]]
- [[_COMMUNITY_Community 61|Community 61]]
- [[_COMMUNITY_Community 62|Community 62]]
- [[_COMMUNITY_Community 63|Community 63]]

## God Nodes (most connected - your core abstractions)
1. `Store` - 34 edges
2. `connect()` - 22 edges
3. `System C: routed (Haiku router + gate)` - 22 edges
4. `v2 (frozen at e9c4f08)` - 20 edges
5. `docling_to_pageindex()` - 16 edges
6. `answer()` - 16 edges
7. `summarize_doc()` - 15 edges
8. `acomplete()` - 14 edges
9. `S3Store` - 13 edges
10. `tree_search()` - 13 edges

## Surprising Connections (you probably didn't know these)
- `test_run_errors_count_as_incorrect()` --calls--> `summarize()`  [INFERRED]
  tests/test_review_fixes.py → eval/stats.py
- `ingest()` --calls--> `Store`  [INFERRED]
  ingest/run.py → rag/storage.py
- `ingest()` --calls--> `parsed_key()`  [INFERRED]
  ingest/run.py → rag/storage.py
- `UploadError` --uses--> `NotFound`  [INFERRED]
  ingest/upload.py → rag/storage.py
- `read_status()` --calls--> `Store`  [INFERRED]
  ingest/upload.py → rag/storage.py

## Hyperedges (group relationships)
- **System C routed pipeline components** — readme_system_c, readme_document_selection, readme_router, readme_evidence_gate, readme_fast_path, readme_deep_path, readme_chunk_backup [EXTRACTED 1.00]
- **Docker compose infrastructure: Postgres, MinIO, Redis** — docker_compose_db_service, docker_compose_minio_service, docker_compose_redis_service, readme_postgres_pgvector, readme_minio_object_storage, readme_redis_reply_cache [EXTRACTED 1.00]
- **v3 held-out comparison of v1, v2, v3 on the same 52 questions** — readme_version_v1, readme_version_v2, readme_version_v3, readme_split_v3, results_results_v3, results_error_analysis_v3 [EXTRACTED 1.00]

## Communities (64 total, 13 thin omitted)

### Community 0 - "Decisions and Versions Log"
Cohesion: 0.06
Nodes (87): docs/decisions.md (build decisions and review outcomes), Answer prompt v2 (direct answer first, standard metric definitions), Ruling: Anthropic SDK instead of LiteLLM, Final review (opus reviewer: 0 Critical, 5 Important, 16 Minor), Answer-prompt rules for financial firms and liquidation value, FinanceBench gold metric-definition disagreement, Rejected: Sonnet 5.5 for analysis answers, Ruling: drop_block for preserved-thinking 400s (+79 more)

### Community 1 - "Evaluation Runner"
Cohesion: 0.07
Nodes (37): Ponytail cleanup pass (2026-11-02), generate(), Answer generation (spec prompt). Same model and prompt for every system., rewrite(), Protocol, answer(), deep_path(), _doc_meta() (+29 more)

### Community 2 - "Docling Tree Adapter"
Cohesion: 0.09
Nodes (25): _attach_block_text(), check_citations(), parse_citations(), Parse <cite/> tags, check each cited page/block was in the retrieved context, re, [(doc, page, block, sentence)] in order of appearance., Code check (one-week scope): every cited page, and block if given, must be in th, Replace <cite/> tags with [n] markers (n = index into cites, de-duplicated by do, render() (+17 more)

### Community 3 - "Answer Pipeline"
Cohesion: 0.07
Nodes (22): ABC, cache(), FileCache, migrate(), Cache of Claude replies, keyed by the request hash (rag/llm.py): a replayed requ, The configured backend (one per process)., The configured backend (one per process)., Forget the cached backend (tests change the configuration). (+14 more)

### Community 4 - "Context Assembly"
Cohesion: 0.16
Nodes (14): _search(), Hit, hybrid_search(), _or_query(), prepare(), Hybrid search: top-50 by vector distance + top-50 by keyword rank, fused with RR, Keyword arm: OR the content words so long questions still match (plainto_tsquery, HNSW returns at most ef_search rows (pgvector default 40); the vector arm needs (+6 more)

### Community 5 - "Reply Cache"
Cohesion: 0.09
Nodes (32): acomplete(), _cache_get(), _cache_put(), _call_api(), complete(), _key(), LLMResult, LLMUnavailable (+24 more)

### Community 6 - "Object Storage Backends"
Cohesion: 0.07
Nodes (15): local_copy(), LocalStore, _missing(), NotFound, File storage for everything that is not in Postgres: source PDFs, Docling's pars, The ETag, which is the content MD5 for the single-part objects put_file writes., Forget the cached backend (tests change the configuration)., Forget the cached backend (tests change the configuration). (+7 more)

### Community 7 - "PDF Upload and Tests"
Cohesion: 0.06
Nodes (46): doc_title(), load_document(), Load one document into Postgres: one transaction per document, delete-then-inser, ('AMD 2022 10-K', '10-K') from 'AMD_2022_10K'; ('Pfizer 2023Q2 10-Q', '10-Q') fr, ('AMD 2022 10-K', '10-K') from 'AMD_2022_10K'; ('Pfizer 2023Q2 10-Q', '10-Q') fr, update_tree(), _ask(), clean_summary() (+38 more)

### Community 8 - "Claude Call Wrapper"
Cohesion: 0.07
Nodes (43): docling_to_pageindex(), nest_numbered(), page_map(), DoclingDocument -> PageIndex-format tree, block-tagged page text, block boxes, i, Within any sibling list holding at least two 'Item N.' (then 'Note N') headings,, Item ref -> page. Real pages where Docling records them (PDF, images);     virtu, Tree, block-tagged page text, block boxes and an item->node map from one Docling, Tree, block-tagged page text, block boxes and an item->node map from one Docling (+35 more)

### Community 9 - "Eval Judge"
Cohesion: 0.13
Nodes (22): category(), main(), Failure categories per system on a split, plus ~5 examples each, and a by-source, _chart(), comparisons(), fmt(), handcheck_agreement(), is_correct() (+14 more)

### Community 10 - "Error Analysis and Charts"
Cohesion: 0.06
Nodes (32): _active_jobs(), ChatRequest, delete_upload(), limit_upload_size(), list_uploads(), page_image(), FastAPI service: POST /chat (SSE), page images with block highlights, documents., Accept a PDF, validate it, and start indexing in the background. Poll GET /uploa (+24 more)

### Community 11 - "Ingest and Upload Job"
Cohesion: 0.13
Nodes (22): clean_title(), delete_index(), delete_upload(), is_upload_id(), list_ready(), User-uploaded PDFs: validation, status files, the indexing job and cleanup.  A f, Remove an uploaded document completely: database rows, PDF, parsed JSON, page im, Remove the document's rows and derived objects (parsed JSON, page images); keeps (+14 more)

### Community 12 - "API Endpoints"
Cohesion: 0.07
Nodes (32): docker-compose.yml (local service stack), db service (pgvector/pgvector:pg17, host port 5433), minio service (S3 :9100, console :9101), redis service (AOF, noeviction, host port 6380), Migration out of data/ into MinIO and Redis, Neutral description prompt for uploads, git_commit(), main() (+24 more)

### Community 13 - "Page Images and Loading"
Cohesion: 0.15
Nodes (15): pdf_key(), make_pdf(), post(), PDF upload: validation, status files, the indexing job, the API endpoints, and i, Uploads go to a temporary local store and log folder; no database, MinIO or mode, sandbox(), test_delete_removes_an_upload_and_never_a_corpus_document(), test_the_pdf_bank_is_listed_and_cannot_be_removed() (+7 more)

### Community 14 - "Compose Services and Migration"
Cohesion: 0.13
Nodes (13): load_questions(), _reply(), Regression tests for the final review's Important findings (written before the f, test_cache_read_can_be_disabled(), test_judge_failure_is_none_not_incorrect(), test_judge_gets_room_to_think(), test_judge_handles_fresh_questions(), test_run_errors_count_as_incorrect() (+5 more)

### Community 15 - "Question Set Builder"
Cohesion: 0.12
Nodes (16): Ask about your own PDF, code:bash (cp .env.example .env              # add ANTHROPIC_API_KEY), code:bash (uv run python -m eval.build_questions                 # spli), code:block3 (ingest/   parse.py (Docling) · adapter.py (tree, block-tagge), Evaluation, Fresh held-out test — 12 new filings, 24 FinanceBench questions, never tuned on, each version run once, Layout, Notes and deviations from the plan (+8 more)

### Community 16 - "Streamlit UI"
Cohesion: 0.21
Nodes (15): apply_review(), build(), build_fresh(), _build_heldout(), build_v3(), fb_label(), _frozen(), load_financebench() (+7 more)

### Community 17 - "Hybrid Search"
Cohesion: 0.19
Nodes (14): Evidence, One retrieved passage: a chunk (fast path) or a page/section read by the tree ag, _agent_backend(), test_agent_explicit_empty_evidence_adds_no_pages(), test_agent_survives_non_list_evidence(), test_agent_unparseable_reply_falls_back_to_pages_read(), _conversation(), Tree-search agent: one per shortlisted document, a hand-written tool loop with a (+6 more)

### Community 18 - "Community 18"
Cohesion: 0.2
Nodes (13): The configured backend (one per process)., The configured backend (one per process)., The configured backend (one per process)., Store, put_pdf(), Put a PDF into the store; returns its key., Put a PDF into the store; returns its key., run_job_with() (+5 more)

### Community 19 - "Community 19"
Cohesion: 0.3
Nodes (11): _run_tool(), _check(), get_document_structure(), get_page_content(), page_markdown(), parse_pages(), PageIndex's tool contract over Postgres. Read-only, scoped to the shortlist on t, The trimmed outline of a document, or of one section's children. (+3 more)

### Community 20 - "Review-Fix Regression Tests"
Cohesion: 0.15
Nodes (19): corpus_docs(), load_catalog(), Document selection: one Haiku call picks the filing(s) a question names from a c, Documents in scope (RAG_CORPUS=core|fresh|all); None means every loaded corpus d, select_docs(), Selection, fake_claude(), A scripted stand-in for Claude so the whole pipeline runs without network or spe (+11 more)

### Community 21 - "Tree Search Tools"
Cohesion: 0.17
Nodes (11): A: 11 failures, A-v1: 34 failures, A-v2: 11 failures, Accuracy by question source, B: 3 failures, B-v1: 23 failures, B-v2: 10 failures, C: 4 failures (+3 more)

### Community 22 - "Community 22"
Cohesion: 0.24
Nodes (9): build_converter(), parse_all(), parse_one(), Parse one PDF with Docling (settings from the spec) -> parsed JSON + page images, has_text_layer(), False for a scanned PDF: OCR is off, so a page without a text layer would index, False for a scanned PDF: OCR is off, so a page without a text layer would index, False for a scanned PDF: OCR is off, so a page without a text layer would index (+1 more)

### Community 23 - "Claude Wrapper Tests"
Cohesion: 0.24
Nodes (9): complete(), LLM wrapper: cache, cost log, spend cap, JSON parsing (fake backend; no network), A scripted reply cached under a request must not be replayed once the real API i, A scripted reply cached under a request must not be replayed once the real API i, test_cache_and_cost_log(), test_cache_prompt_sets_top_level_cache_control(), test_drop_mismatched_thinking_uses_binding_beta(), test_fake_replies_never_served_to_real_backend() (+1 more)

### Community 24 - "UI Tests"
Cohesion: 0.18
Nodes (10): A: 20 failures, A-norerank: 21 failures, A-norerank-v1: 31 failures, A-v1: 29 failures, Accuracy by question source, B: 13 failures, B-v1: 22 failures, C: 7 failures (+2 more)

### Community 25 - "Chunking and Embeddings"
Cohesion: 0.1
Nodes (22): bank(), fresh_app(), Headless UI check (Streamlit AppTest) against a running API. Skipped unless RAG_, A PDF with no text layer fails with a clear message and leaves nothing behind on, Whole upload flow through the UI: upload -> indexed -> auto-pinned -> offered ag, A PDF with no text layer fails with a clear message and leaves nothing behind on, A PDF with no text layer fails with a clear message and leaves nothing behind on, A PDF with no text layer fails with a clear message and leaves nothing behind on (+14 more)

### Community 26 - "Test Fixtures"
Cohesion: 0.31
Nodes (8): assemble(), blocks_of(), hits_to_evidence(), page_blocks(), Context assembly: chunk hits -> block evidence; dedupe, budget in rank order, or, {(doc, page): {block ref: text}} for the requested pages., Render each chunk as the block-tagged Docling items it was built from (keeps blo, Returns (evidence_blocks string, included) with included = {"pages": {(doc, page

### Community 27 - "Financial Statements Injection"
Cohesion: 0.18
Nodes (10): Build decisions and review outcomes, Files and cache out of data/ (2026-11-02), PDF bank, one list, resilient summaries (3 November 2026), PDF upload (2026-11-02), Ponytail pass (2026-11-02), Ponytail pass 3 and one-command start, Uploads can be selected again (2 November 2026), v2 — "improve all the metrics" (2026-11-01/02) (+2 more)

### Community 28 - "Docling Parse Step"
Cohesion: 0.22
Nodes (8): A: 9 failures, A-v1: 12 failures, Accuracy by question source, B: 6 failures, B-v1: 5 failures, C: 4 failures, C-v1: 7 failures, Error analysis — fresh split

### Community 29 - "Statements Tests"
Cohesion: 0.28
Nodes (8): grade(), handcheck(), judge_run(), latest_rows(), LLM judge against the gold answer; writes eval/runs/<run>.judged.jsonl. Hand-che, (correct, reason, cost). None = the judge failed (truncated or unparseable reply, CSV of n judged answers for a human to grade; agreement is computed by eval.stat, CSV of n judged answers for a human to grade; agreement is computed by eval.stat

### Community 30 - "Community 30"
Cohesion: 0.33
Nodes (6): load_tree(), KeyError, The primary financial statements of a filing, found by section title, as extra e, First tree section of each kind (income, balance sheet, cash flows) whose title, statement_evidence(), statement_pages()

### Community 31 - "Held-out Compare Script"
Cohesion: 0.29
Nodes (6): isolated_llm(), local_store(), private_reply_cache(), A temporary folder as the object store, so a test never touches MinIO or the rea, Every test gets its own empty file cache, so none reads or fills the real Redis, Fresh call log, cache and spend total; restores the real backend afterwards.

### Community 32 - "Corpus Definition"
Cohesion: 0.29
Nodes (7): The PDF was refused; the message is safe to show to the user., The PDF was refused; the message is safe to show to the user., Page count of a readable, unencrypted PDF within the page limit; UploadError oth, Page count of a readable, unencrypted PDF within the page limit; UploadError oth, UploadError, validate_pdf(), ValueError

### Community 33 - "Community 33"
Cohesion: 0.4
Nodes (5): documents(), health(), apply_schema(), connect(), Postgres connection helpers (psycopg 3 + pgvector).

### Community 34 - "Package Marker"
Cohesion: 0.67
Nodes (3): _node(), Statement pages are found by section title: the statements themselves, not notes, test_statement_pages_picks_the_statements_not_their_analysis()

### Community 57 - "Community 57"
Cohesion: 0.25
Nodes (7): content, stop_reason, usage, cache_read, cache_write, input_tokens, output_tokens

### Community 58 - "Community 58"
Cohesion: 0.25
Nodes (7): content, stop_reason, usage, cache_read, cache_write, input_tokens, output_tokens

### Community 59 - "Community 59"
Cohesion: 0.25
Nodes (7): content, stop_reason, usage, cache_read, cache_write, input_tokens, output_tokens

### Community 60 - "Community 60"
Cohesion: 0.25
Nodes (7): content, stop_reason, usage, cache_read, cache_write, input_tokens, output_tokens

### Community 61 - "Community 61"
Cohesion: 0.4
Nodes (5): The job writes `ready` just before its process exits; removing the document in t, The job writes `ready` just before its process exits; removing the document in t, The job writes `ready` just before its process exits; removing the document in t, The job writes `ready` just before its process exits; removing the document in t, test_delete_right_after_ready_waits_for_the_job_to_exit()

## Knowledge Gaps
- **293 isolated node(s):** `Central settings: paths, models, thresholds, budgets. Values come from .env when`, `Streamlit chat over the filings, with cited pages and highlighted blocks.      u`, `doc_id -> {title, pages, kept} of every finished upload on the server, newest fi`, `Poll an indexing job until it ends (about a minute per 50 pages) and show its pr`, `Remove a failed upload's leftover status file and log from the server.` (+288 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **13 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Store` connect `Community 18` to `Answer Pipeline`, `Object Storage Backends`, `PDF Upload and Tests`, `Claude Call Wrapper`, `Error Analysis and Charts`, `Ingest and Upload Job`, `Page Images and Loading`, `Community 22`?**
  _High betweenness centrality (0.153) - this node is a cross-community bridge._
- **Why does `connect()` connect `Community 33` to `Evaluation Runner`, `Docling Tree Adapter`, `Context Assembly`, `PDF Upload and Tests`, `Error Analysis and Charts`, `Ingest and Upload Job`, `Hybrid Search`, `Community 19`, `Review-Fix Regression Tests`, `Test Fixtures`, `Community 30`?**
  _High betweenness centrality (0.139) - this node is a cross-community bridge._
- **Why does `summarize_doc()` connect `PDF Upload and Tests` to `Claude Call Wrapper`, `Ingest and Upload Job`, `Community 30`?**
  _High betweenness centrality (0.085) - this node is a cross-community bridge._
- **Are the 23 inferred relationships involving `Store` (e.g. with `ingest()` and `read_status()`) actually correct?**
  _`Store` has 23 INFERRED edges - model-reasoned connections that need verification._
- **Are the 20 inferred relationships involving `connect()` (e.g. with `delete_index()` and `_page_markdown()`) actually correct?**
  _`connect()` has 20 INFERRED edges - model-reasoned connections that need verification._
- **Are the 2 inferred relationships involving `System C: routed (Haiku router + gate)` (e.g. with `pipeline.py` and `System D: routed (Jev router + gate)`) actually correct?**
  _`System C: routed (Haiku router + gate)` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Are the 3 inferred relationships involving `v2 (frozen at e9c4f08)` (e.g. with `tune split, A: 57.4%, $0.0020/q` and `tune split, B: 76.6%, $0.0039/q`) actually correct?**
  _`v2 (frozen at e9c4f08)` has 3 INFERRED edges - model-reasoned connections that need verification._