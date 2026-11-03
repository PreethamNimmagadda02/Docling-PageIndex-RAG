# Graph Report - Docling-PageIndex-RAG  (2026-11-04)

## Corpus Check
- 83 files · ~64,523 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1223 nodes · 1976 edges · 84 communities (69 shown, 15 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 340 edges (avg confidence: 0.79)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `b34167d3`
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
- [[_COMMUNITY_Community 64|Community 64]]
- [[_COMMUNITY_Community 65|Community 65]]
- [[_COMMUNITY_Community 66|Community 66]]
- [[_COMMUNITY_Community 67|Community 67]]
- [[_COMMUNITY_Community 68|Community 68]]
- [[_COMMUNITY_Community 69|Community 69]]
- [[_COMMUNITY_Community 70|Community 70]]
- [[_COMMUNITY_Community 71|Community 71]]
- [[_COMMUNITY_Community 72|Community 72]]
- [[_COMMUNITY_Community 73|Community 73]]
- [[_COMMUNITY_Community 74|Community 74]]
- [[_COMMUNITY_Community 75|Community 75]]
- [[_COMMUNITY_Community 76|Community 76]]
- [[_COMMUNITY_Community 77|Community 77]]
- [[_COMMUNITY_Community 78|Community 78]]
- [[_COMMUNITY_Community 79|Community 79]]
- [[_COMMUNITY_Community 80|Community 80]]
- [[_COMMUNITY_Community 83|Community 83]]

## God Nodes (most connected - your core abstractions)
1. `Store` - 45 edges
2. `connect()` - 26 edges
3. `System C: routed (Haiku router + gate)` - 22 edges
4. `v2 (frozen at e9c4f08)` - 20 edges
5. `docling_to_pageindex()` - 19 edges
6. `summarize_doc()` - 19 edges
7. `answer()` - 19 edges
8. `pdf_key()` - 18 edges
9. `_reply()` - 17 edges
10. `tree_search()` - 17 edges

## Surprising Connections (you probably didn't know these)
- `test_stats_drops_rows_not_in_the_split()` --calls--> `load_questions()`  [INFERRED]
  tests/test_eval.py → eval/build_questions.py
- `test_run_errors_count_as_incorrect()` --calls--> `summarize()`  [INFERRED]
  tests/test_review_fixes.py → eval/stats.py
- `ingest()` --calls--> `Store`  [INFERRED]
  ingest/run.py → rag/storage.py
- `UploadError` --uses--> `NotFound`  [INFERRED]
  ingest/upload.py → rag/storage.py
- `delete_index()` --calls--> `connect()`  [INFERRED]
  ingest/upload.py → rag/db.py

## Hyperedges (group relationships)
- **System C routed pipeline components** — readme_system_c, readme_document_selection, readme_router, readme_evidence_gate, readme_fast_path, readme_deep_path, readme_chunk_backup [EXTRACTED 1.00]
- **Docker compose infrastructure: Postgres, MinIO, Redis** — docker_compose_db_service, docker_compose_minio_service, docker_compose_redis_service, readme_postgres_pgvector, readme_minio_object_storage, readme_redis_reply_cache [EXTRACTED 1.00]
- **v3 held-out comparison of v1, v2, v3 on the same 52 questions** — readme_version_v1, readme_version_v2, readme_version_v3, readme_split_v3, results_results_v3, results_error_analysis_v3 [EXTRACTED 1.00]

## Communities (84 total, 15 thin omitted)

### Community 0 - "Decisions and Versions Log"
Cohesion: 0.06
Nodes (83): docs/decisions.md (build decisions and review outcomes), Answer prompt v2 (direct answer first, standard metric definitions), Ruling: Anthropic SDK instead of LiteLLM, Final review (opus reviewer: 0 Critical, 5 Important, 16 Minor), Answer-prompt rules for financial firms and liquidation value, FinanceBench gold metric-definition disagreement, Rejected: Sonnet 5.5 for analysis answers, Ruling: drop_block for preserved-thinking 400s (+75 more)

### Community 1 - "Evaluation Runner"
Cohesion: 0.06
Nodes (41): Ponytail cleanup pass (2026-11-02), generate(), Answer generation (spec prompt). Same model and prompt for every system; the dom, rewrite(), Protocol, answer(), deep_path(), hint_pages() (+33 more)

### Community 2 - "Docling Tree Adapter"
Cohesion: 0.06
Nodes (37): A, B, C, documents, all, by_system, cost, frozen_v3_rerun_on_final_code (+29 more)

### Community 3 - "Answer Pipeline"
Cohesion: 0.06
Nodes (25): ABC, cache(), FileCache, migrate(), Cache of Claude replies, keyed by the request hash (rag/llm.py): a replayed requ, The configured backend (one per process)., The configured backend (one per process)., The configured backend (one per process). (+17 more)

### Community 4 - "Context Assembly"
Cohesion: 0.07
Nodes (33): chunk_document(), _chunker(), embed_passages(), embed_query(), embedder(), HybridChunker (embedding model's tokenizer) + bge-small-en-v1.5 embeddings, link, Chunks with contextualized text, the tree node of their first item, and their pa, Chunks with contextualized text, the tree node of their first item, and their pa (+25 more)

### Community 5 - "Reply Cache"
Cohesion: 0.08
Nodes (34): acomplete(), _cache_get(), _cache_put(), _call_api(), complete(), _key(), LLMResult, LLMUnavailable (+26 more)

### Community 6 - "Object Storage Backends"
Cohesion: 0.06
Nodes (17): local_copy(), LocalStore, _missing(), NotFound, File storage for everything that is not in Postgres: source PDFs, Docling's pars, The ETag, which is the content MD5 for the single-part objects put_file writes., Forget the cached backend (tests change the configuration)., Forget the cached backend (tests change the configuration). (+9 more)

### Community 7 - "PDF Upload and Tests"
Cohesion: 0.06
Nodes (47): clean_summary(), Drop replies that ask for the text instead of summarizing it (blank beats mislea, Drop replies that ask for the text instead of summarizing it (blank beats mislea, Drop replies that ask for the text instead of summarizing it (blank beats mislea, PageIndex-format section tree, node(), A section of a document tree, as stored in documents.tree., big_tree() (+39 more)

### Community 8 - "Claude Call Wrapper"
Cohesion: 0.09
Nodes (37): docling_to_pageindex(), nest_numbered(), page_map(), DoclingDocument -> PageIndex-format tree, block-tagged page text, block boxes, i, Within any sibling list holding at least two 'Item N.' (then 'Note N') headings,, Item ref -> page, from the page Docling records for each item (the previous item, Tree, block-tagged page text, block boxes and an item->node map from one Docling, Tree, block-tagged page text, block boxes and an item->node map from one Docling (+29 more)

### Community 9 - "Eval Judge"
Cohesion: 0.07
Nodes (38): category(), main(), Failure categories per system on a split, plus ~5 examples each, and a by-source, _chart(), comparisons(), fmt(), handcheck_agreement(), is_correct() (+30 more)

### Community 10 - "Error Analysis and Charts"
Cohesion: 0.05
Nodes (39): _active_jobs(), ChatRequest, delete_document(), delete_upload(), documents(), health(), limit_upload_size(), list_uploads() (+31 more)

### Community 11 - "Ingest and Upload Job"
Cohesion: 0.12
Nodes (26): delete_document(), delete_upload(), is_upload_id(), list_ready(), new_doc_id(), User-uploaded PDFs: validation, status files, the indexing job and cleanup.  An, Remove an uploaded document completely: database rows, PDF, parsed JSON, page im, Remove a document completely: database rows, PDF, parsed JSON, page images, stat (+18 more)

### Community 12 - "API Endpoints"
Cohesion: 0.11
Nodes (18): add_upload(), discard(), documents(), footer(), health(), Streamlit chat over PDFs (the SEC filings and your own), with cited pages and hi, Every document on the server (your uploads first, then the evaluation filings),, doc_id -> {title, pages, kept} of every finished upload on the server, newest fi (+10 more)

### Community 13 - "Page Images and Loading"
Cohesion: 0.08
Nodes (27): pdf_key(), counts(), make_pdf(), post(), PDF upload: document ids, validation, status files, the indexing job, and the AP, The command line is `python -m ingest.upload <doc_id>`; anything else is refused, A temporary object store and log folder; MinIO and the real logs are not touched, The PDF bank is gone: an old `kept` flag in a status object changes nothing. (+19 more)

### Community 14 - "Compose Services and Migration"
Cohesion: 0.13
Nodes (14): load_questions(), _agent_backend(), Regression tests for the final review's Important findings (written before the f, test_agent_explicit_empty_evidence_adds_no_pages(), test_agent_survives_non_list_evidence(), test_agent_unparseable_reply_falls_back_to_pages_read(), test_judge_failure_is_none_not_incorrect(), test_judge_handles_fresh_questions() (+6 more)

### Community 15 - "Question Set Builder"
Cohesion: 0.1
Nodes (20): Ask about your own PDF, code:bash (cp .env.example .env              # add ANTHROPIC_API_KEY), code:bash (uv run python -m eval.build_questions                 # spli), code:block3 (ingest/   parse.py (Docling) · adapter.py (tree, block-tagge), Documents: your PDFs and the filings, Evaluation, Fresh held-out test — 12 new filings, 24 FinanceBench questions, never tuned on, each version run once, Indexing time (+12 more)

### Community 16 - "Streamlit UI"
Cohesion: 0.19
Nodes (16): apply_review(), build(), build_fresh(), _build_heldout(), build_v3(), fb_label(), _frozen(), load_financebench() (+8 more)

### Community 17 - "Hybrid Search"
Cohesion: 0.25
Nodes (10): Evidence, One retrieved passage: a chunk (fast path) or a page/section read by the tree ag, test_statements_are_added_for_filings_only(), _conversation(), Tree-search agent: one per shortlisted document, a hand-written tool loop with a, Turn the agent's {block, page, why} list into page evidence (full block-tagged p, Turn the agent's {block, page, why} list into page evidence (full block-tagged p, _resolve() (+2 more)

### Community 18 - "Community 18"
Cohesion: 0.22
Nodes (14): put_pdf(), queued(), A new upload whose status is `queued`, as the API leaves it before the job start, Put a PDF into the store; returns its key., Put a PDF into the store; returns its key., run_job_with(), status(), test_job_failure_reports_the_reason_and_leaves_nothing_indexed() (+6 more)

### Community 19 - "Community 19"
Cohesion: 0.3
Nodes (11): _run_tool(), _check(), get_document_structure(), get_page_content(), page_markdown(), parse_pages(), PageIndex's tool contract over Postgres. Read-only, scoped to the shortlist on t, The trimmed outline of a document, or of one section's children. (+3 more)

### Community 20 - "Review-Fix Regression Tests"
Cohesion: 0.27
Nodes (16): fake_claude(), _need_amd(), The pipeline with a scripted Claude: systems A, B, C end to end on the real data, When every tree agent fails (a rate limit, say) and nothing else was found, the, Nothing pinned: the evaluation filings only. Pinned: exactly the pinned document, run(), test_a_question_searches_the_filings_unless_documents_are_pinned(), test_agent_explicit_empty_evidence_adds_no_pages() (+8 more)

### Community 21 - "Tree Search Tools"
Cohesion: 0.17
Nodes (11): A: 11 failures, A-v1: 34 failures, A-v2: 11 failures, Accuracy by question source, B: 3 failures, B-v1: 23 failures, B-v2: 10 failures, C: 4 failures (+3 more)

### Community 22 - "Community 22"
Cohesion: 0.11
Nodes (22): load_document(), build_converter(), parse_all(), parse_one(), Parse one PDF with Docling (settings from the spec) -> parsed JSON + page images, ingest(), Ingest parsed filings into Postgres; optionally write Haiku node summaries., delete_index() (+14 more)

### Community 23 - "Claude Wrapper Tests"
Cohesion: 0.16
Nodes (14): _reply(), complete(), LLM wrapper: cache, cost log, spend cap, JSON parsing (fake backend; no network), A scripted reply cached under a request must not be replayed once the real API i, A scripted reply cached under a request must not be replayed once the real API i, A scripted reply cached under a request must not be replayed once the real API i, test_cache_and_cost_log(), test_cache_prompt_sets_top_level_cache_control() (+6 more)

### Community 24 - "UI Tests"
Cohesion: 0.18
Nodes (10): A: 20 failures, A-norerank: 21 failures, A-norerank-v1: 31 failures, A-v1: 29 failures, Accuracy by question source, B: 13 failures, B-v1: 22 failures, C: 7 failures (+2 more)

### Community 25 - "Chunking and Embeddings"
Cohesion: 0.09
Nodes (37): bank(), caption_count(), doc_ids(), doc_list(), fresh_app(), Headless UI check (Streamlit AppTest) against a running API. Skipped unless RAG_, The N of the sidebar caption 'N documents · spent $X of $Y cap'., A PDF with no text layer fails with a clear message and leaves nothing behind on (+29 more)

### Community 26 - "Test Fixtures"
Cohesion: 0.21
Nodes (11): assemble(), blocks_of(), hits_to_evidence(), page_blocks(), Context assembly: chunk hits -> block evidence; dedupe, budget in rank order, or, {(doc, page): {block ref: text}} for the requested pages., {(doc, page): {block ref: text}} for the requested pages., Render each chunk as the block-tagged Docling items it was built from (keeps blo (+3 more)

### Community 27 - "Financial Statements Injection"
Cohesion: 0.15
Nodes (12): Build decisions and review outcomes, Files and cache out of data/ (2026-11-02), General by design: domain profiles (4 November 2026), PDF bank, one list, resilient summaries (3 November 2026), PDF upload (2026-11-02), Ponytail pass (2026-11-02), Ponytail pass 3 and one-command start, Round 2 on 26 more documents, one document model, and a clean-up pass (4 November 2026) (+4 more)

### Community 28 - "Docling Parse Step"
Cohesion: 0.22
Nodes (8): A: 9 failures, A-v1: 12 failures, Accuracy by question source, B: 6 failures, B-v1: 5 failures, C: 4 failures, C-v1: 7 failures, Error analysis — fresh split

### Community 29 - "Statements Tests"
Cohesion: 0.28
Nodes (8): grade(), handcheck(), judge_run(), latest_rows(), LLM judge against the gold answer; writes eval/runs/<run>.judged.jsonl. Hand-che, (correct, reason, cost). None = the judge failed (truncated or unparseable reply, CSV of n judged answers for a human to grade; agreement is computed by eval.stat, CSV of n judged answers for a human to grade; agreement is computed by eval.stat

### Community 30 - "Community 30"
Cohesion: 0.29
Nodes (7): load_tree(), KeyError, The primary financial statements of a filing, found by section title, as extra e, First tree section of each kind (income, balance sheet, cash flows) whose title, First tree section of each kind (income, balance sheet, cash flows) whose title, statement_evidence(), statement_pages()

### Community 31 - "Held-out Compare Script"
Cohesion: 0.22
Nodes (9): isolated_llm(), local_store(), private_reply_cache(), A temporary folder as the object store, so a test never touches MinIO or the rea, Documents a test adds to the real database. The live stack also holds real user, Every test gets its own empty file cache, so none reads or fills the real Redis, Every test gets an empty private file cache (none reads or fills the real Redis, A temporary folder as the object store, so a test never touches MinIO or the rea (+1 more)

### Community 32 - "Corpus Definition"
Cohesion: 0.07
Nodes (32): docker-compose.yml (local service stack), db service (pgvector/pgvector:pg17, host port 5433), minio service (S3 :9100, console :9101), redis service (AOF, noeviction, host port 6380), Migration out of data/ into MinIO and Redis, Neutral description prompt for uploads, git_commit(), main() (+24 more)

### Community 33 - "Community 33"
Cohesion: 0.18
Nodes (25): A, B, C, decline, right, finance, health & forms, legal & government, manuals & standards (+17 more)

### Community 34 - "Package Marker"
Cohesion: 0.08
Nodes (25): A, B, C, hard, lookup, multi, para, table (+17 more)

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
Cohesion: 0.13
Nodes (20): _ask(), has_body(), _page_markdown(), Haiku node summaries (spec prompt) and a one-paragraph description per document., The title chosen at upload time (an upload's id says nothing about it); filings, Summaries are independent: a section whose call keeps failing is left without on, One Haiku call. A failure (rate limit, overload, timeout) is retried after a gro, Summaries are independent: a section whose call keeps failing is left without on (+12 more)

### Community 64 - "Community 64"
Cohesion: 0.16
Nodes (10): Profile, profile_for(), Domain profiles: the wording and extras of the pipeline that depend on what kind, FILINGS for the evaluation filings (nothing pinned, or only filings); GENERAL as, FILINGS for the shared filing corpus (nothing pinned, or only filings); GENERAL, Domain profiles: the shared filings keep their evaluated wording, every other PD, sha(), test_only_documents_outside_the_corpus_switch_to_the_general_profile() (+2 more)

### Community 65 - "Community 65"
Cohesion: 0.25
Nodes (7): agent_backend(), A scripted stand-in for Claude so the whole pipeline runs without network or spe, The tree-search agent's first turn: it asks for page 54., A tree-search agent that reads page 54, then ends with `final_json` as its answe, _read_page_54(), test_agent_survives_non_list_evidence(), test_agent_unparseable_reply_falls_back_to_pages_read()

### Community 66 - "Community 66"
Cohesion: 0.18
Nodes (11): cited, cost, decline, hedged, hit, p50, right, strict (+3 more)

### Community 67 - "Community 67"
Cohesion: 0.18
Nodes (11): cited, cost, decline, hedged, hit, p50, right, strict (+3 more)

### Community 68 - "Community 68"
Cohesion: 0.17
Nodes (13): doc_title(), Load one document into Postgres: one transaction per document, delete-then-inser, ('AMD 2022 10-K', '10-K') from 'AMD_2022_10K'; ('Pfizer 2023Q2 10-Q', '10-Q') fr, AMD 2022 10-K' from 'AMD_2022_10K'; 'Pfizer 2023Q2 10-Q' from 'Pfizer_2023Q2_10Q, The title a document was given when it was uploaded; the evaluation filings deri, stored_title(), update_tree(), apply_schema() (+5 more)

### Community 69 - "Community 69"
Cohesion: 0.18
Nodes (14): corpus_docs(), load_catalog(), Document selection: one Haiku call picks the document(s) a question names from a, Documents in scope (RAG_CORPUS=core|fresh|all); None means every loaded corpus d, Documents in scope when nothing is pinned (RAG_CORPUS=core|fresh|all): the evalu, select_docs(), Selection, test_corpus_docs_is_always_a_list_of_filings() (+6 more)

### Community 70 - "Community 70"
Cohesion: 0.18
Nodes (11): cited, cost, decline, hedged, hit, p50, right, strict (+3 more)

### Community 71 - "Community 71"
Cohesion: 0.18
Nodes (11): api(), client(), live_client(), The job writes `ready` just before its process exits; removing the document in t, The job writes `ready` just before its process exits; removing the document in t, start(job=None) -> a TestClient on the API whose indexing job is replaced by a s, The job writes `ready` just before its process exits; removing the document in t, The job writes `ready` just before its process exits; removing the document in t (+3 more)

### Community 72 - "Community 72"
Cohesion: 0.2
Nodes (10): deep, fast, fast->deep, n, right, n, right, n (+2 more)

### Community 73 - "Community 73"
Cohesion: 0.5
Nodes (4): fallback_description(), Used when the model declines to describe the document: its title, size and top-l, Used when the model declines to describe the document: its title, size and top-l, Used when the model declines to describe the document: its title, size and top-l

### Community 74 - "Community 74"
Cohesion: 0.5
Nodes (4): clean_title(), Display title from the uploaded file name (never used as a path)., Display title from the uploaded file name (never used as a path)., Display title from the uploaded file name (never used as a path).

### Community 75 - "Community 75"
Cohesion: 0.2
Nodes (10): forbidden_hits, handbook_runs, summary, docs, errors, injection, n_docs, n_questions (+2 more)

### Community 76 - "Community 76"
Cohesion: 0.22
Nodes (9): The PDF was refused; the message is safe to show to the user., The PDF was refused; the message is safe to show to the user., The PDF was refused; the message is safe to show to the user., Page count of a readable, unencrypted PDF within the page limit; UploadError oth, Page count of a readable, unencrypted PDF within the page limit; UploadError oth, Page count of a readable, unencrypted PDF within the page limit; UploadError oth, UploadError, validate_pdf() (+1 more)

### Community 77 - "Community 77"
Cohesion: 0.25
Nodes (8): wins, A_not_B, all_right, all_wrong, B_not_A, C_not_A, C_not_B, n

### Community 78 - "Community 78"
Cohesion: 0.43
Nodes (8): page_key(), log_of(), objects_of(), Everything a document leaves in storage: PDF, parsed JSON, a page image, its sta, stage_objects(), test_delete_document_removes_every_trace_of_one_document(), test_delete_is_refused_with_409_while_indexing_and_nothing_is_removed(), test_delete_removes_the_rows_and_every_stored_object()

### Community 79 - "Community 79"
Cohesion: 0.67
Nodes (3): Uploads go to a temporary local store and log folder; no database, MinIO or mode, temp_store, and the removal of a document's index rows is recorded instead of ru, sandbox()

## Knowledge Gaps
- **478 isolated node(s):** `Central settings: paths, models, thresholds, budgets. Values come from .env when`, `Streamlit chat over PDFs (the SEC filings and your own), with cited pages and hi`, `Every document on the server (your uploads first, then the evaluation filings),`, `Poll an indexing job until it ends (about a minute per 50 pages) and show its pr`, `The document count and spend, refreshed every 10 s; a change made elsewhere (ano` (+473 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **15 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `round` connect `Community 22` to `Evaluation Runner`, `Docling Tree Adapter`, `Reply Cache`, `Claude Call Wrapper`, `Error Analysis and Charts`?**
  _High betweenness centrality (0.235) - this node is a cross-community bridge._
- **Why does `answer()` connect `Evaluation Runner` to `Community 64`, `Corpus Definition`, `Community 69`, `Reply Cache`, `Review-Fix Regression Tests`, `Community 22`, `Test Fixtures`?**
  _High betweenness centrality (0.150) - this node is a cross-community bridge._
- **Why does `Store` connect `Ingest and Upload Job` to `Answer Pipeline`, `Object Storage Backends`, `Claude Call Wrapper`, `Error Analysis and Charts`, `Page Images and Loading`, `Community 78`, `Streamlit UI`, `Community 18`, `Community 22`?**
  _High betweenness centrality (0.141) - this node is a cross-community bridge._
- **Are the 33 inferred relationships involving `Store` (e.g. with `ingest()` and `new_doc_id()`) actually correct?**
  _`Store` has 33 INFERRED edges - model-reasoned connections that need verification._
- **Are the 24 inferred relationships involving `connect()` (e.g. with `delete_index()` and `_page_markdown()`) actually correct?**
  _`connect()` has 24 INFERRED edges - model-reasoned connections that need verification._
- **Are the 2 inferred relationships involving `System C: routed (Haiku router + gate)` (e.g. with `pipeline.py` and `System D: routed (Jev router + gate)`) actually correct?**
  _`System C: routed (Haiku router + gate)` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Are the 3 inferred relationships involving `v2 (frozen at e9c4f08)` (e.g. with `tune split, A: 57.4%, $0.0020/q` and `tune split, B: 76.6%, $0.0039/q`) actually correct?**
  _`v2 (frozen at e9c4f08)` has 3 INFERRED edges - model-reasoned connections that need verification._