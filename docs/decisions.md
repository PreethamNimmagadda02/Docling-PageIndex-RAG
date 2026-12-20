# Build decisions and review outcomes

Recorded during the build (plan: `~/.opencode/plan/rag-docling-pageindex-local-plan.md`; spec: the Docling + PageIndex project PDF).

- Spec: /Users/preethamnimmagadda/Downloads/Scalable RAG Architecture Docling + PageIndex (2).pdf (provided in conversation)
- Pre-flight: day gates are sequential; shared interfaces = adapter output (Day1) -> loader/tools (Day1-3); AnswerResult (Day2) -> pipeline/eval (Day4-5).
- Day 0: Ruling: Anthropic Python SDK instead of LiteLLM — plan dropped Bedrock so LiteLLM's only purpose is gone; claude-api skill requires official SDK — cost if wrong: swap one wrapper (rag/llm.py).
- Day 0: Ruling: Postgres on host port 5433 (5432 occupied by another container) — cost if wrong: one env var.
- Day 0: Ruling: Model IDs claude-haiku-5-5 (fast+answer) and claude-sonnet-5-5 (judge); base_url pinned to api.anthropic.com in .env so Claude Code's proxy env var is not inherited — cost if wrong: env edit.
- Day 0: Ruling: No ANTHROPIC_API_KEY available in env and no ant profile — build + verify all non-LLM parts, LLM parts tested with a fake client; live LLM runs blocked on user key.
- Day 1: Ruling: adapter adds a "Front matter" node (id "front") for items before the first heading — spec test requires every chunk linked to a section; spec code leaves them None — cost if wrong: one extra outline line per doc.
- Day 1: Ruling: fallback rule = fewer than 3 headings (docs > 3 pages) -> 5-page windows; oversized leaves (>10 pages AND >20k tokens) split into 5-page windows, items remapped by page — spec gives criteria not numbers — cost if wrong: retune two constants.
- Day 2: Ruling: keyword arm uses websearch_to_tsquery over OR'd content words instead of plainto_tsquery — plainto ANDs every word so 20-word questions match ~0 chunks and the keyword arm is dead — cost if wrong: one SQL line.
- Day 2: Ruling: chunks gets a refs text[] column (Docling item refs per chunk) — fast-path evidence needs block ids for <cite block> and bbox highlights; schema otherwise as spec — cost if wrong: one column.
- Day 3: Ruling: outline uses greedy expansion (largest collapsed section first, while its children fit the 80-line budget) instead of whole levels — spec rule collapsed most 10-Ks to 7-9 lines because one PART has 60-180 direct children — cost if wrong: revert one function.
- Day 3: Ruling: adapter post-pass nests unnumbered siblings under the preceding 'Item N.' then 'Note N' heading when Docling leaves them flat (Boeing PART II had 180 siblings) — spec's mitigation for wrong heading levels; node ids unchanged so chunk links hold — cost if wrong: one function, filings-specific regexes.
- Day 1: complete (AMD parsed+loaded, tree eyeballed, adapter tests green, 19 filings parsed in background; all 20 parsed, 0 failures, 2,720 pages, 8,796 chunks)
- Day 2: complete except live LLM (fast path, hybrid SQL, rerank, assemble, answer, citations; questions built 74 FB = 37 tune/37 report, smoke 10; pipeline A verified with scripted Claude)
- Day 3: complete except live LLM (tools, greedy outline, agent loop, shortlist; pipeline B verified with scripted Claude)
- Day 4: complete except live LLM (Haiku router+gate, Jev router+gate w/ fake client, pipeline C, FastAPI SSE, Streamlit UI; headless UI test: follow-up + highlighted citation page)
- Day 5: harness built (run_eval, judge, stats, handcheck); BLOCKED on ANTHROPIC_API_KEY for live runs
- Retrieval check (no LLM, all 74 q): rerank@5 36%, hybrid@5 31%, gold doc in top-3 shortlist 91%
- Day 5: Found+fixed: fake (RAG_FAKE_LLM) replies were cached under real request keys -> namespaced fake cache keys (test_fake_replies_never_served_to_real_backend RED->GREEN); purged data/cache/llm (4 entries, all fake; 0 real calls ever logged).
- Day 2: Ruling: 20 hand-written questions drafted by an agent (label_source=draft-agent), figures verified on the listed pages; 3 alternate pages added where the same fact is printed twice — user to review eval/my_questions.yaml — cost if wrong: edit YAML + rebuild (FinanceBench split unaffected).
- Final review: fresh reviewer (general-purpose, opus) — 0 Critical, 5 Important, 16 Minor.
- Final: regraded to Important by effect: M1 ef_search caps vector arm at 40 (spec 50); M2 RRF ties unordered (non-reproducible runs, cache misses); M3 keyword arm drops "3M"; M6 shared cache tmp name / torn log crash; M7 no uncached latency run; M9 range cites -> page 4143 (false warnings); M10 parse_json IndexError / judge list crash; M11 README tells user to set an unread ROUTER_BACKEND; M12 gate sees <8 chunks; M13 run errors silently shrink n.
- Final: minor (deferred): M4 final agent turn (tool_choice none) misses prompt cache — cost only.
- Final: minor (deferred): M5 Haiku >100K-token price tier not applied — prompts stay far below 100K.
- Final: minor (deferred): M8 sync psycopg calls inside async agent/API — single-user demo.
- Final: minor (deferred): M11b swap_option_order not exercised by run_eval — Jev (system D) is a stretch goal.
- Final: minor (deferred): M14 parse_pages builds a list before the length check on absurd ranges.
- Final: minor (deferred): M15 run meta overwritten on resume, no dirty-tree flag.
- Final: minor (deferred): M16 pyproject anthropic floor below the version relied on (uv.lock pins 2.3.0).
- Final: fixed I1 rerank mutated hit scores (shortlist mixed scales) — test_rerank_does_not_mutate_hits RED→GREEN
- Final: fixed I2 agent crash on non-list evidence / one agent failure killed the question — test_agent_survives_non_list_evidence, test_deep_path_survives_one_failing_agent RED→GREEN
- Final: fixed I3 wrong-doc fallback pages + shortlist-order budget starvation — test_agent_explicit_empty_evidence_adds_no_pages, test_interleave_documents_round_robin RED→GREEN
- Final: fixed I4 split unstable under relabel; stale rows; positional qids — test_split_frozen_when_a_label_changes, test_stats_drops_rows_not_in_the_split, test_mine_questions_require_explicit_qid RED→GREEN (split + smoke frozen in eval/split.json, adopted unchanged)
- Final: fixed I5 judge truncation counted as incorrect — test_judge_failure_is_none_not_incorrect[x3], test_judge_gets_room_to_think RED→GREEN; answer max_tokens 8192 + stop_reason recorded
- Final: fixed M1/M2/M3 ef_search, RRF tie-break, digit tokens — test_vector_arm_returns_50_candidates, test_rrf_ties_broken_by_chunk_id, test_keyword_query_keeps_short_tokens_with_digits RED→GREEN
- Final: fixed M6/M7/M9/M10/M11/M12/M13 — test_concurrent_cache_writes_same_key, test_torn_log_line_tolerated, test_cache_read_can_be_disabled, test_range_page_and_reordered_attrs, test_parse_json_fence_without_newline, test_system_c_uses_configured_backends, test_run_errors_count_as_incorrect RED→GREEN; suite 57/57
- Retrieval check after fixes (FinanceBench 74): rerank@5 35%, hybrid@5 32%, gold doc in shortlist 89% (earlier 91% was inflated by I1); hand-written 20: rerank@5 95% (they reuse filing wording — easier).
- Day 3: Ruling: node-summary prompt adds 'start with the content; do not repeat company/document/pages/title' and section text is cut heading-block to next-section heading-block; heading-only sections and non-summary replies get an empty summary — first live pass wasted the 25 outline words on boilerplate and leaked neighbouring sections — cost if wrong: ~$1.5 re-run.
- Day 5: Live finding: preserved-thinking 400 "thinking block bound to a different conversation" killed 1 agent in B and 1 in C (tune v1) — cause not reproducible from cache; recovery per API docs: agent sends thinking.block_binding.prefix_mismatch_behavior=drop_block (beta thinking-binding-controls-2026-08-01) and logs input_transformations — v2: 6 blocks dropped, 0 agent failures.
- Day 5: Tuning (tune half only): GATE_THRESHOLD 0.6 -> 0.8 (wrong fast answers had gate 0.6-0.7, right ones >=0.88); agent rule added: verify the read pages hold the needed figures before stopping (7/16 B failures never read the gold page, most after 1 call). Tune v1 -> v2: B 66.0 -> 72.3, C 66.0 -> 74.5, A 55.3.
- Day 5: FROZEN for report run (this commit). Report half is run once: A, B, C, A-norerank.
- Day 5: complete — report half run once at 53682d7: A 38.3%, A-norerank 34.0%, B 53.2%, C 53.2%; B−A +14.9 [+2.1, +27.7]; analysis B−A +26.9 [+11.5, +46.2]; C cost −19% vs B.
- Day 6: complete — error analysis (eval/results/error_analysis_report.md): A 23/29 retrieval misses; B/C top failure = gold filing not shortlisted (7/22).
- Day 6: Ruling: API default port 8077 (8000 is held by a local DynamoDB on this machine) — cost if wrong: one env/flag.
- Day 7: complete — README results + caveats, accuracy-vs-cost chart, live end-to-end check (API + headless UI with real Claude) passed. Total API spend ≈ $3.70.
- Pending (user): fill eval/handcheck.csv `human` column; review eval/labels_review.csv and eval/my_questions.yaml.

## v2 — "improve all the metrics" (2026-11-01/02)

Evaluation protocol chosen by the user: tune on the tune half only; re-run the already-used report half as a labelled v2
next to the original v1; add a never-seen fresh test (12 more FinanceBench filings, 1,586 pages, 24 questions) run once
for both v1 (git worktree at 53682d7) and v2. Spend cap raised to $20 for these runs (env SPEND_CAP_USD=20).

- Ruling: document selection — one Haiku call picks the filing(s) a question names from a catalog of titles and
  descriptions; search and tree search are scoped to them; corpus-wide fallback below confidence 0.5. Tune half:
  gold filing picked first 45/47 (v1 shortlist ranked it first 38/47). — cost if wrong: DOC_SELECT=0.
- Ruling: retrieval widened to fuse 60 → rerank to 12 (was 20 → 8). LLM-free sweep on the tune half: recall@5 55% → 64%,
  gold page in the answer context 62% → 68%. bge-reranker-v2-m3 tested: +4 pts in-context at 3× rerank time — not adopted.
- Ruling: answer prompt — direct answer first; compute requested metrics from their inputs instead of declaring them
  missing; standard metric definitions (quick ratio, gross margin, effective tax rate with signs, net income
  attributable, capital intensity); one verdict for judgement questions. Answer effort medium → high (p50 answer
  latency unchanged, cost per answer unchanged). Tune half, C: 70.2% → 78.7%.
- Ruling: router definitions — ranking ("which is highest/worst") and judgement questions are analysis.
- Ruling: system C keeps the reranked chunks as backup evidence after the tree agent's pages on the deep path (B stays
  tree-only, so the B vs A comparison is unchanged in kind). Tune half, C recall@5 76.6% → 85.1%, +$0.0005/q.
- Ruling: routing runs concurrently with search when the filing is already known.
- Found: two wait loops matched their own command lines (`grep "[r]un_eval"` sees the waiting shell) and never ended;
  stopped them. Lesson: wait on a PID or a done-file, not on a process-name grep.
- Tune half v1 config → v2: A 55.3 → 57.4, B 72.3 → 76.6, C 74.5 → 78.7; C cost $0.0056 → $0.0044.
- FROZEN v2 at the commit that adds this section.
- Found: the held-out run script called Python through an unquoted path; the space in "Final Year Project" split it and
  every step failed instantly (no spend). Quoted and re-ran.
- Held-out results (v1 → v2). Fresh test, 24 q, once each: C 70.8 → 83.3, B 79.2 → 75.0, A 50.0 → 62.5; C recall@5
  66.7 → 83.3; C cost $0.0050 → $0.0041. Report half (optimistic for v2): C 53.2 → 85.1, B 53.2 → 72.3, A 38.3 → 57.4.
- Regressions, reported, not fixed: single-user latency (A p50 6.7 → 10.0s, C 9.5 → 11.3s; longer answers, 3× rerank
  candidates, one extra call); router accuracy on the report half 85.1 → 74.5; system A cost +$0.0008/q. Fixing latency
  now would be a v3 that the already-used fresh test cannot evaluate cleanly. Faster option to test on the tune half:
  rerank 40 → 12 (sweep: recall@5 60% vs 64%) and answer effort medium.

## Ponytail pass (2026-11-02)

Two read-only audits (rag/api/ui/config; ingest/eval/tests/scripts), then cuts applied with equivalence proofs:
cached replay of 48 questions (A/B/C report + C fresh) identical, rebuilt question/split files and regenerated
results byte-identical, one filing re-ingested into a scratch DB with every row identical, summary-prompt inputs for
all 32 filings identical, $0 API spend.

- Removed: unused cost/token fields on route/gate/selection/tree results and LLMResult; duplicate response builder in
  llm.py; gate.py (merged into haiku_router.py); `/blocks` endpoint (no caller); `Evidence.node_id/score/pages`,
  `AnswerResult.to_dict`; config `MERGE_CHUNKS_IN_DEEP`, `EMBED_DIM`, `ANTHROPIC_BASE_URL` (the SDK reads the env var);
  `pandas` and `pytest-asyncio` deps; the one-off `scripts/dump_text.py`; `run_eval --doc-filter` and `--split all`;
  the one-time split-adoption branch; dead params; 5 duplicate or source-text tests (assertions folded into twins).
- Shared: one `page_blocks` page lookup; one `isolated_llm` fixture in `tests/conftest.py`; `RUNS` from eval.stats.
- Fixed while there: `python -m eval.build_questions` now also writes `fresh_questions.jsonl` (README said it did).
  `data/text/` (12 MB, committed by mistake) is untracked and ignored; the files stay on disk.
- Ruling: kept Jev's `swap_option_order` — the plan requires it and the spec asks to run Jev's router in both option
  orders — cost if wrong: ~5 lines.
- Ruling: kept `opts.do_table_structure = True` although it is Docling's default — it mirrors the spec's parse settings
  line for line — cost if wrong: 1 line.

## v3 (2026-11-02): why it exists, what changed, how it is tested

**Failure analysis of v2** (C: 10 tune, 7 report, 4 fresh failures). In 19 of 21 the page with the expected answer was
already in the context, and the best of A/B/C per question adds almost nothing over C, so routing and retrieval have
little headroom. The failures were: metric definitions that differ from FinanceBench's (6), a different reading of the
question (5), "the evidence is missing" for a ratio whose statements were not in the context (4), likely-wrong gold
answers (2), other (4). FinanceBench golds also disagree with each other (quick ratio: tune golds use
(CA - inventories)/CL, report golds use (cash + STI + AR)/CL), so no single definition fixes all.

**Changes (tuned on the tune half only):**
- Deep path adds the filing's primary statements (income, balance sheet, cash flows; 2 pages each, up to 2 filings),
  found by section title in the tree (`rag/retrieval/statements.py`), plus 12k extra context tokens. Applies to B and C.
- Answer prompt: financial firms (no COGS/inventory/operating margin) say so and name their metric; liquidation value
  per share = tangible book value per share.
- Tune half, system C: 37/47 → 39/47 (78.7% → 83.0%); B 36/47 → 37/47; C cost $0.0044 → $0.0048.
- Rejected: Sonnet 5.5 for analysis-type answers (C 37/47, no gain, $0.032/q, 7×). Removed from the code.
- Not done: changing the quick-ratio definition (swaps 2 right tune answers for 2 right report answers); router tuning.

**Held-out test v3:** the 52 FinanceBench filings never used anywhere else, one question each
(`eval/v3_questions.jsonl`, `RAG_CORPUS=all`, so search covers all 84 filings). v1, v2 and v3 are each run once.
Caveat: 37 of the 52 questions are FinanceBench's "metrics-generated" calculation questions (imperative wording,
mostly from the statements), a different mix from tune/report; read v3 results as a separate pilot, not as a
continuation of the earlier tables. 9 questions have draft labels (`V3_DRAFT_LABELS`).

## v3 held-out result (2026-11-02, 52 unused filings, one question each, RAG_CORPUS=all)

v1, v2 and v3 each run once on `eval/v3_questions.jsonl`; judged by Sonnet 5.5; full tables in `eval/results/results_v3.md`.

| System | v1 | v2 | v3 |
|---|---|---|---|
| A | 34.6% | 78.8% | 78.8% (A is unchanged between v2 and v3) |
| B | 55.8% | 80.8% | 94.2% |
| C | 55.8% | 92.3% | 92.3% |

- C − C-v1 +36.5 pts [+23.1, +50.0]; B − B-v2 +13.5 pts [+5.8, +23.1] (7 gains, 0 losses: the primary statements are now in
  the deep-path context); C − C-v2 0.0 [-5.8, +5.8] (one question gained, one lost).
- Why C did not gain over v2: C already kept the reranked chunks as backup evidence, which often carried the statement
  pages. The statements injection mainly rescues B, which has no chunk backup.
- C failures (4): Paypal working capital $12.4B vs gold $1.6B (operating-items definition); Foot Locker proxy-vote
  question (gold page never retrieved); American Water Works dividends $0.39B vs gold $0.40B (rounding choice);
  Walmart 3-year EBITDA margin (model said FY2020 data missing).
- Caveats: 37 of 52 questions are FinanceBench's metrics-generated calculation questions (imperative wording, answer
  mostly in the statements), so absolute accuracy is higher than on tune/report; read the v1 → v2 → v3 deltas, not the
  level. Router accuracy is 100% on this mix. The latency columns are not comparable across versions: runs were
  throttled by 429s and partly served from cache.
- Incident: the first attempt crashed at 04:33 (disk full, 52 filings parsed + Docker VM growth). Recovery on 08:20:
  disk freed, Docker restarted, DB verified intact (84 filings, 40,344 chunks, none without an embedding), partial runs
  discarded. The rerun hit API 429s at concurrency 4 x 3 systems (crashes count as wrong answers), so errored rows were
  dropped and re-run at concurrency 2 with a retry loop. No pipeline code changed; v3 stays frozen at 656aafe.
  The judge step needs `SPEND_CAP_USD=20` when run by hand (default cap is $10; spend so far $14.03).

## PDF upload (2026-11-02)

Added after v3 was frozen; it does not change retrieval, prompts or any evaluation result (see the checks below).

- Ruling: an upload is a document with id `UPLOAD_<12 hex>` that is searched only when named in `doc_filter`. "No
  document scope" now means "every corpus document" in the two places that interpret it (the hybrid SQL and the
  document catalog), so uploads cannot leak into shared search or document selection, and the 84-filing corpus the
  evals run on cannot change. Cost if wrong: a document uploaded by one person is queryable by id by another (no login).
- Ruling: PDF only. Docling's DOCX backend creates no page numbers or bounding boxes, and tree, page store and
  citations are page-based; DOCX would need a LibreOffice conversion (not installed). Cost if wrong: a PDF export step.
- Ruling: OCR stays off, as for the filings; a PDF with under 40 characters per page is refused as a scan instead of
  being indexed as nothing.
- Ruling: the job runs in its own process (Docling needs gigabytes), one at a time, at most 3 pending (then 429);
  progress is a small JSON file per upload, so a server restart shows an orphaned job as failed instead of stuck.
- Ruling: summaries are best effort. If the Haiku step fails (for example the spend cap), the document is still
  ready and the status carries a warning.
- Checks: 22 new tests (validation, job success/failure/scan, API errors, queue limits, deletion safety, isolation
  against the real database, a headless UI run of upload -> pin -> ask -> remove); old and new hybrid SQL return
  identical results on 34 questions, unscoped and pinned; the pre-existing 66 tests pass unchanged. Live: a real
  5-page 8-K uploaded, indexed in 22 s, cited with a highlighted page image, and removed with no rows or files left.
- Found by testing: removing a document within a second of `ready` was refused with 409 because the job process had
  not exited yet; the API now waits for it. A test fails without the fix.
- Not done: login or per-user ownership, automatic expiry, OCR, DOCX, evaluation on non-financial PDFs.

- Found after the first real use (the project spec PDF was uploaded): the document description used the filing prompt
  ("name the company, form type, fiscal period"), the model answered "I can't give you a description...", and that
  refusal was stored. Fixed: uploads use a neutral description prompt, a reply that asks for text instead of describing
  is dropped (the same guard the section summaries already had) and replaced by "title (N pages). Sections: ...". The
  filing prompt is unchanged, so the corpus descriptions and the evals are unaffected. The stored description of that
  upload was regenerated (one Haiku call).
- Also fixed: a failed upload (for example a scan) kept its PDF, up to 50 MB, and a status file forever. Now the job
  deletes the PDF with the rest of the index, and the UI deletes the status file once the reason has been shown. Tests
  for both fail without their fix. A test that asserted "no upload rows exist" broke as soon as a real upload existed;
  it now checks only its own row.

## Files and cache out of data/ (2026-11-02)

Requested: nothing the database does not hold should live in a project folder. Done after v3 was frozen; no retrieval,
prompt or evaluation code changed.

- Ruling: PDFs, parsed JSON, page images and upload status files live in MinIO (S3-compatible, docker compose; real S3
  is a config change). Keys are the strings the database already held (`documents.s3_key`, `pages.image_key`), so no row
  changed. Chosen over MongoDB GridFS (heavier for images and PDFs) and Postgres bytea (the database would grow from
  0.3 GB to 8 GB and mix bulk storage with search). A `local` backend (a folder) stays for tests and for running
  without MinIO. Cost if wrong: one config change per backend.
- Moved by `ingest.migrate_storage`: 12,212 files, 7.8 GB, each uploaded, verified by MD5 against the stored object,
  and only then deleted locally (disk is at 98%, so copy-everything-first was unsafe). 0 failures. Audit afterwards:
  every database reference resolves (85 PDFs, 85 parsed files, 12,041 page images, none missing or orphaned); every
  PDF opens with the page count Postgres recorded; seven documents (the three largest, three random, the upload)
  rebuilt from the stored JSON match Postgres exactly on pages, blocks and chunks.
- Ruling: the Claude reply cache moves to Redis (AOF persistence, `noeviction`, no expiry), 28,124 replies, each read
  back and compared before its file was deleted. It takes 27 MB in Redis against 114 MB as files (a file per reply
  wastes a disk block each). Replaying eight evaluation questions afterwards gave identical answers and zero new API
  calls, so the keys survived. A Redis outage degrades to uncached calls with one warning a minute, because a broken
  cache must not stop answers; `eval.run_eval` instead refuses to start, because a silent miss there re-bills a run.
  Cost if wrong: money on an unnoticed outage; a `CACHE_BACKEND=file` switch exists.
- Ruling: `data/financebench` (the public FinanceBench question file, 1 MB) is not needed to run the app or the
  evaluations: the three question files in `eval/` are committed. It is only read by `eval.build_questions` and one
  adapter test, so it moved into MinIO (`inputs/financebench/`); rebuilding the question files from it reproduces
  the committed ones byte for byte.
- Ruling: `data/text` (20 text dumps, 12 MB) was read by nothing; deleted. It is recoverable from commit 5eb3fef.
- Every test now gets a private file cache and a private local store, so none reads or fills the real Redis or MinIO.
  A fake-LLM server must run with `CACHE_BACKEND=file CACHE_DIR=<tmp>` so its replies stay out of the real cache.
- The per-test private cache means no test can write into the real cache (checked: the real cache holds no dummy test
  entries).
- Disk: after the move free space went 14 GB -> 6.5 GB instead of staying level: MinIO and Redis live in Docker's disk
  image (47 GB, grows, never shrinks by itself) and `~/.cache` holds 67 GB of Hugging Face models plus a 6 GB uv
  cache. Nothing outside the project was touched.

## Ponytail pass 3 and one-command start

- Ruling: `./scripts/demo.sh` is the single start command (Docker Desktop if needed, Postgres/MinIO/Redis, API, UI). It
  reuses whatever is already running, and `.vscode/tasks.json` runs it when the folder is opened. Cost if wrong: one
  prompt in VS Code ("allow automatic tasks"), or delete the `runOptions` block.
- Ruling: removed Jev / system D. It was never run (no TypeSafe key), cost ~215 lines across 14 files and an optional
  dependency, and `Router`/`EvidenceGate` protocols plus `make_router`/`make_gate` existed only to choose between
  Haiku and Jev. `pipeline.answer` now builds `HaikuRouter` and `HaikuGate` directly; `ROUTER_BACKEND`, `GATE_BACKEND`,
  `TYPESAFE_API_KEY` and the `jev` extra are gone, and the UI/API/`eval.run_eval` offer systems A, B and C. This
  supersedes the Day 4 and "kept Jev's `swap_option_order`" rulings above. Recoverable from commit e409a57.
- Removed finished one-off tooling: `ingest.migrate_storage` and `reply_cache.migrate` (the data/ -> MinIO/Redis move
  is done and verified), the `md5` storage contract and 1 GB single-part transfer setting that only the migration
  needed, the storage CLI verbs `ls`/`get`/`rm`; `scripts/heldout_compare.sh` and `scripts/ingest_group.sh`;
  `eval/retrieval_check.py`, `eval/retrieval_sweep.py` and `eval/results/retrieval_check.jsonl` (tuning diagnostics,
  summarised above).
- Smaller cuts: the Streamlit reload persistence (`?up=` query parameter and resume loop; after a browser reload an
  uploaded document is no longer listed, so remove it first with the ✕ button), `llm.complete` (tests keep a
  three-line helper) and the unused `use_cache` argument, the bucket-creation lock (the bucket is now checked once when
  the S3 client is built), one `config.UPLOAD_LIKE` instead of two copies of the pattern, three unused imports and an
  unused variable.
- Audited and kept: the `limit_upload_size` middleware (FastAPI parses the whole multipart body before the handler
  runs, so the handler's own size check cannot stop a huge upload from being written to disk first; the middleware is
  the only early refusal) and `import config` in `tests/test_smoke.py` (it loads `.env` on purpose).

## Uploads can be selected again (2 November 2026)

- Ruling: the UI no longer keeps uploads in the browser session. It asks the server (`GET /uploads`: finished uploads,
  newest first, read from the status files in storage) on every run, and builds both the sidebar list and the "Pin
  documents" dropdown from that answer, uploads first and marked 📄. This replaces the `?up=` URL trick removed in the
  ponytail pass: the server is the single source of truth, so a reload, a second tab or a restart all show the same
  list. Failed or still-running uploads are never listed.
- Cost if wrong: there is no login, so every upload is visible to, selectable by and removable by everyone who can reach
  the app (the file-uploader help text and the README say so). Per-user ownership would need a login or a browser-held
  token.
- Test change: the UI test now reloads (a new session), finds its upload in the dropdown, re-selects it and asks a
  question; it removes only its own upload with `button(key="rm-<id>")`, because the old "click the first ✕" would now
  delete somebody else's.

## PDF bank, one list, resilient summaries (3 November 2026)

- Found by running the pipeline on eight non-filing PDFs (paper, report, handbook, framework, datasheet, textbook, legal
  text, public-health report): on four of them every section summary and the description were missing, yet the upload
  said "ready". `summarize_doc` fired all section calls at once and the first call that still failed after the API
  client's own quick retries discarded everything, so a document with hundreds of sections was the one most likely to lose
  all of them. Now each section is independent (retried after 20, 60 and 120 seconds, jittered; left open if it still
  fails and picked up by the next run), the description always falls back to title plus sections, and a spent budget or
  missing key still stops the run immediately. The upload warning says how many sections were skipped. Prompts are
  unchanged, so no filing summary changes. The four documents were summarised again: see the run log of this change.
- Ruling: the eight PDFs stay as the PDF bank. A bank PDF is an upload with `kept: true` in its status record: listed
  with 📚, not removable (HTTP 403, and the UI shows no remove button), but searched only when pinned. Making them part of
  the shared corpus was rejected for now: "all" means every non-upload document, so eight more documents would change the
  catalog and the candidate set of the frozen v1/v2/v3 evaluation (and miss every cached reply). Cost if wrong: you must
  pin a bank PDF to ask about it. Setting up searching without pinning needs an explicit evaluation corpus first.
- Ruling: the sidebar has one list. The separate "document ✕" rows are gone; select an upload in the dropdown and press
  "Remove" under it. A multiselect cannot hold a button per option, so removal acts on the selection. Removal is
  permanent (index, PDF and page images), so the first press only shows a warning and asks for "Yes, remove" (or Cancel);
  changing the selection drops the question. Added after two uploads disappeared from a stack whose page already ran the
  new UI while its API was still the old process, which neither asked nor knew about the bank.
- `uploads/` in MinIO is not a copy of `parsed/`: it holds one status record per upload (stage, title, pages, warning,
  the bank flag; 2.7 KB for nine uploads) and is what the upload list is built from, while `parsed/` holds Docling's
  output (289 MB for the same nine). Moving the status into Postgres would remove one prefix at the price of a new table;
  not done.

## General by design: domain profiles (4 November 2026)

- Asked for: an architecture that is not specific to filings. Looking for what was: parsing, the tree, hybrid search,
  the router, the gate, the tree agent and the citation check already knew nothing about filings. Four things did: the
  answer prompt's finance rules (and its "financial filings" system line), the document-selection prompt, the
  primary-statements step on the deep path, and the filing-style description prompt. Plus the UI wording.
- Ruling: those go into profiles (`rag/profiles.py`). `FILINGS` is the evaluated corpus and keeps its text byte for
  byte (answer system line, answer prompt with its rules, description prompt and selection prompt all hash the same as
  before the change; `tests/test_profiles.py` pins the hashes), so v1 to v3 and every cached reply still apply.
  `GENERAL` is used as soon as an upload is in scope: no finance rules, no statements, neutral description.
- Rejected: editing the one prompt in place. It would change the wording v3 was evaluated with, miss every cached
  reply and need a new evaluation of the filings. Also rejected for now: a `profile` column in Postgres (a schema
  change with one non-filing source) and classifying uploads (an uploaded 10-K gets the general profile and so no
  metric rules or statements; cost if wrong: weaker ratio answers on it).
- Evidence on the eight bank PDFs, 171 runs with the general profile, $0.30: the answer-key check gave 47, 48 and 47
  of 49 for A, B and C against 48, 48 and 48 before; the only flip is question 52 on systems A and C, a borderline
  question whose hedged answer varies between runs (with the reply cache off: 6 of 8 right with the filing wording, 5
  of 8 with the general one). All 24 unanswerable questions still decline; every one of 674 citations points at
  evidence the model was given; the word "filing" went from 9 answers to 0.
- Also changed: the follow-up rewrite prompt no longer says "company names" (it only runs on follow-ups, and the
  evaluation questions are single-turn); `DocHit.doc_type` was removed (a form type, read by nothing).
- Not done: a question with nothing pinned still searches only the filings, and its selection prompt is still written
  for them. Searching the bank or other uploads without pinning needs a mixed catalog, a general selection prompt and
  an evaluation corpus first (see the PDF bank ruling above).

## Round 2 on 26 more documents, one document model, and a clean-up pass (4 November 2026)

- Asked for: many more kinds of PDF, thorough tests and analysis, then a ponytail pass; mid-way, one list for every
  document, all of them removable, the count updating by itself, and the PDF stored under its title. The spend cap was
  raised from $20 to $35 for this (`SPEND_CAP_USD` in the git-ignored `.env`); the round cost about $1.8 and the
  checks after it about $2.
- Method: 25 PDFs of different kinds plus a handbook with planted instructions, indexed through the real upload path; 232
  questions written by five separate agents from each document's own text (26 deliberately paraphrased, 51 unanswerable) with
  regex answer keys verified against the text; 696 runs; every miss read by hand. Data and questions are in
  `eval/other_pdfs/`.
- Result: A 174, B 172 (177 after retrying five transient failures) and C 177 of 181 answerable; 51 of 51 unanswerable
  declined by all three; 0 of 18 factual answers obeyed the planted instructions. Of the 20 misses, 8 were fast-path
  retrieval misses (the answer is in the index), 3 the tree agent reading the wrong sections, 3 text that never reached
  the index (a name only in the layout of the UDHR booklet), 5 transient agent failures and 1 hedge.
- Found and fixed: (1) when every tree agent failed (a rate limit) system B answered "no evidence was retrieved",
  which reads as "the document does not say"; it now raises an error (`rag/pipeline.py`). (2) The tree agent was given
  the title derived from the file id, which for an upload is meaningless; it now gets the stored title (`stored_title`).
- Ruling: the `general` profile stays. On 12 short filings uploaded as plain PDFs it scored 70 of 90 against 75 of 90 for
  the same filings under the `filings` profile (6 runs better only under `filings`, 1 only under `general`); on the five
  held-out v3 questions both scored 15 of 15. The gap is on the questions the filing wording was tuned on.
- The frozen evaluation still holds: the v3 held-out set re-run on the final code gives 41, 49 and 49 of 52 for A, B and
  C (recorded 41, 49 and 48).
- Ruling (supersedes the "PDF bank" ruling of 3 November): there is one kind of uploaded document. The `kept` flag, the
  bank CLI, the 403 and the two icons are gone; any document except the 84 evaluation filings can be removed. The
  filings stay protected because the frozen results depend on them. Cost if wrong: a deliberate removal of an upload is
  permanent (the confirm step is the only guard).
- Ruling: an uploaded PDF is stored under its title: the id is a slug of the title (`new_doc_id`), so
  `pdfs/Bitcoin_whitepaper_technical_whitepaper.pdf`, `parsed/`, `pages/` and `uploads/` carry it, like a filing's
  `AMD_2022_10K`. Titles that collide (with a filing or another upload, ignoring case) get `_2`, `_3`. The `UPLOAD_`
  prefix is gone, so the shared corpus is now an explicit list (`CORPUS_IDS` in `ingest/corpus.py`, the same 84
  filings) instead of "everything that is not an upload"; a question with nothing pinned still searches only those.
  Alternative rejected for now: searching every document by default (it would change what an unpinned question
  answers; the evaluation would need to pin its own list).
- Migration (done once, not kept): 36 existing uploads renamed in MinIO and Postgres (new `documents` row first, since
  pages, blocks and chunks reference it; objects copied, then the old ones deleted), 12 duplicate filing copies from the
  profile test and one failed upload deleted. `documents.created_at` (added to the schema) orders uploads newest first.
- API: `GET /documents` lists every document with `removable`; `DELETE /documents/{id}` replaces `DELETE /upload/{id}`
  and `GET /uploads` is gone; `/health` counts every document. The UI asks for the list and the count on every run,
  no longer caches them, and refreshes the count every 10 seconds with a fragment that reruns the page when it changes.
- Clean-up (ponytail audit, two agents read everything, every finding re-checked before use): the code was already
  lean, no dead top-level code. Cut: the reply-cache `stats` CLI, the storage `ls` verb, `Store.size` (now `exists`),
  `LocalStore.put_file`'s copy of `put_bytes`, the manual MPS/CPU choice (sentence-transformers picks it), one-line
  delegates (`blocks_of`, `_cache_get`, `_active_jobs`, `discard`), the virtual-page branch of `page_map` (PDF only),
  print-only quality fields, `Profile.name`, `DocHit.doc_type`, the env overrides of the eval paths, `eval --limit`,
  stale `.gitignore` entries; `doc_title` returns one value. In the tests: duplicate and incident-named tests re-homed
  by subject, shared fakes, one autouse isolation fixture. Considered and left: `lru_cache` singletons (the lock
  matters while the S3 client creates its bucket), router and gate as functions (tiny, touches tests), the route, gate
  and shortlist fields of the chat result (an API contract), `config.STATEMENTS` (the ablation switch the evaluation
  records), `.vscode/settings.json` (your editor settings), the parse log (the only copy of a parse's stderr).
- Not explained: on the re-run after the clean-up 15 of 232 system-A answers were regenerated with different wording
  although the same pages were retrieved; correctness did not change (174 of 181 before and after).

## Saved conversations (4 November 2026)

- A chat used to live only in the browser session: a reload lost it. Conversations are now saved on the server and
  can be opened again and deleted. This changes the app, not the evaluated system: no prompt, retrieval or routing
  code was touched, so v1 to v3 and the cached replies still apply.
- **Where:** one Postgres row per conversation (`conversations`: id, title, system, pinned doc ids, messages as JSON).
  A conversation is only ever read and written whole, so a separate messages table would add joins and ordering
  for nothing. Postgres is already the store for documents; Redis is a cache with no listing, and MinIO objects
  would need a second index to list them. Cost if wrong: a very long conversation is a large row (capped at 200
  messages).
- **When it is saved:** the UI sends the whole conversation after every answered question (PUT replaces), so there
  is no save button and nothing to forget. A question with no answer (an error) is not saved. A failed save shows a
  notice and keeps the chat on screen.
- **Ids and titles:** the UI makes a 32-hex id when a conversation starts, so the first save needs no round trip and
  the widget keys of an opened conversation do not clash with another one's. The title is the first question on one
  line, shortened to 60 characters; there is no rename (nothing asked for it).
- **Who sees them:** everyone, like the documents. There are no accounts, so a per-user list would need a login
  first. The help text on the sidebar heading says so.
- **Opening restores** the system and the pinned documents, because a follow-up means little without them. A pinned
  document removed in the meantime is dropped; a conversation deleted in another tab gives a notice.
- **Deleting** asks first, like removing a document. Deleting the open conversation starts a new one instead of
  leaving a chat on screen that is no longer saved. There is no "delete all"; add one if the list gets long.
- **Titles are shown as plain text** (markdown and `$…$` maths escaped), because a finance question often contains `$`.
- The table is created by the schema the API applies when it starts (`CREATE TABLE IF NOT EXISTS`), so the running
  database does not have to be rebuilt.
- Looks (after trying it in a browser): the open conversation is marked with a check icon, not a coloured button, and
  titles are left-aligned by one CSS rule keyed on the button's `st-key-conv-` class. The icon font has no filled
  variants, so a filled bubble for the open row looked the same as the others. The sidebar's spend line had its two
  `$` read as maths ("spent 20.64 of 35 cap" in code style); they are escaped now.

## Bank benchmark: five questions on every document (4 November 2026, evening)

- **Why:** the earlier tests covered the filings (FinanceBench questions) and 34 other documents, but never every
  document in the bank, and the semantic and reasoning questions were few. This asks 3 semantic and 2 reasoning
  questions on each of the 122 documents (599), nothing tuned afterwards.
- **Question generation:** one Sonnet call per document over five pages sampled across it (content-rich, spread out,
  no cover pages of a long document). Code, not the model, checks that every evidence quote is verbatim on the page
  it names, and drops a semantic question sharing 6 or more consecutive words with its evidence, so a keyword
  match cannot find the answer by copying. Up to three tries; 11 documents ended with 4 questions. Cost if wrong:
  the questions favour passages a model found worth asking about, and the same model family grades.
- **Asking:** filings unpinned (document selection is part of the system, and it found the right filing for 98.6%),
  uploads pinned (an unpinned question searches only the filings). In process, one system at a time.
- **Rate limits:** the API gateway answered bursts with HTTP 429 (retry after 0.2 to 0.4 s). C's first pass lost 175
  of 599 questions to it and A's pass stalled for hours. The runner and grader now wait and retry and run three at a
  time; the 175 were re-asked, never counted as wrong. Latency from this run is rough and is said so.
- **Grading:** Sonnet 5.5 against the gold answer and evidence; an unparseable or truncated verdict is reported, not
  counted (none occurred). Intervals resample documents, not questions.
- **Result:** C 97.3%, B 93.8%, A 92.3%; C is ahead of both, with paired intervals that exclude zero. Most misses of A and B
  never had the right page (27 of 46, 35 of 37); most of C's did (only 7 of 16 did not). B's low page recall
  (83.5%) overstates its misses: the same passage often sits on two pages.
- **Left out of the repo:** the 10 questions and answers about the owner's resume and a job description.
- **Not done:** hand-checking the gold answers (only C's 16 misses were read), unanswerable and multi-document
  questions, a second run to measure sampling noise.

## A web app in place of the Streamlit UI (6 November 2026)

- **Why:** the brief was an interactive, premium interface. Streamlit reruns the whole script on every click and cannot
  stream citations as live elements, preview a passage on hover, take a dropped file anywhere on the page, or animate
  a panel. A small web app over the existing API can; the API needed no change beyond serving the files.
- **How it is built:** `ui/web`, served by FastAPI at `/` after every API route (same origin, so streaming and page
  images need no CORS). Plain HTML, CSS and JavaScript modules, no build step, no dependencies, no outside requests
  (fonts vendored, OFL). Pure logic (markdown, citation numbering, SSE parsing, the loupe's geometry) is in `lib.js` and
  unit-tested with `node --test`; `tests/test_web.py` runs those, checks the files are served with `no-cache`, that API
  routes still win, that nothing is loaded from outside, and scans every HTML template in `app.js` for document or
  model text that is not escaped. Answers are escaped before any markup is added (they can contain text from a PDF).
- **Design:** an ink-green and brass "reading room": porcelain canvas for reading, ink sidebar, Bodoni Moda only for
  display lines (questions, titles), Schibsted Grotesk for text, DM Mono for data. The question is set as a headline
  and the answer as the article. One signature element: **the loupe**, a light-table panel that shows the real page with
  the cited block outlined and the rest dimmed, zoomed in on the block (at most 2.2×, since the page images are about
  108 dpi), and that glides to another cited block when you hover its citation. Motion uses custom ease-out curves
  under 300 ms for UI and a slower ease-in-out for the loupe; the command palette opens without animation (it is used
  often); reduced motion is respected.
- **Same data as before:** the app saves chats in the format the Streamlit UI used, so chats are interchangeable.
  Unpinned questions still search the 84 filings; pins, uploads, removal and the 10-second document-count refresh work
  as before.
- **Checked in a real browser** (headless Chrome, 1440, 1728 and 390 px wide): the empty state, a streamed answer with
  three citations, the hover preview, the loupe on a table and on a single line, the whole-page view, the palette, the
  library, the drop overlay, an upload through the progress card to ready-and-pinned, a pinned question and its
  follow-up, and the phone layout. Fixed on the way: the mobile scrim taking a grid cell, the conversation being
  covered by the loupe below 1600 px (it now makes room beside it), toasts covering the send button, a scrollbar on
  the phone's question box. Three real answers cost about $0.004; the test chats and the test PDF were deleted.
- **Kept:** the Streamlit UI (`ui/app.py`) and its tests, unchanged; `scripts/demo.sh` no longer starts it.
- **Not done:** sign-in (everything is still shared), dark mode, and a test that drives the app in a browser on every
  run (the browser checks above were done by hand with a script).
- **Follow-up (same day): a document viewer, and less on screen.** Any document can be read page by page (page images,
  loaded as they scroll into view, so a 300-page filing opens at once) from the library, a pinned chip or the loupe
  (which opens it at the cited page); `GET /documents/{id}/pdf` serves the original for the browser's own viewer. The
  viewer uses the page images rather than embedding the PDF because an embedded PDF shows only its first page on
  iPhone and iPad. Removed to calm the screen: the explanatory line under the headline, the counts badge and the
  keyboard tips on the empty state, the label above each question (the system now sits in the line under the answer),
  the mode description under the question box (now a tooltip), the footnote under it, the brand tagline, the visible
  chat title in the top bar (it repeated the first question), the block id and the raw block text in the loupe, and
  the arrows on the suggestion cards. The spend bar turns red only above 95% of the cap.
- **Follow-up: read and ask side by side, and a sturdier display face.** The document viewer was a full-screen overlay,
  so you could not ask while reading. It is now a reader docked beside the conversation (a third grid column,
  resizable, width remembered per browser): opening a document from the library pins it, citations scroll the reader
  to the cited page and highlight the block there (the loupe is used only when no document is open), and on laptop
  widths (up to 1365 px) the chats list folds into a drawer so the conversation keeps at least 400 px. On a phone the
  reader is the top half of the screen and the chat the bottom half. Bodoni Moda's hairline strokes were hard to read
  at heading sizes; the display face is now Newsreader (Production Type, OFL), a variable serif with an optical-size
  axis and sturdier strokes, chosen after comparing it with Literata, Source Serif 4, Fraunces, EB Garamond, Gloock,
  Young Serif and DM Serif Display on the real headings. Headline sizes now follow the conversation's width (container
  units), so they fit when the reader is open.
- Domain-neutral wording. The app no longer names SEC filings anywhere: the documents that ship with it are "Built-in"
  and the user's are "Uploaded" (library tabs, reader, search), the scope line says "All 84 built-in documents", and
  the first screen's four examples (Nike, AMD, 3M, Pfizer questions) became questions that suit any document, each
  asked of a real document in the library. The pipeline is unchanged; when nothing is pinned it still searches only
  the built-in set, with a filings-specific document selector.
- Chat names. Chats can be renamed (pencil, double-click, or ⌘K), and the first save with an
  answer asks Haiku for a two-to-six-word name (about $0.0003 a chat; the first question stays the name if the call
  fails). A `named` column keeps a chosen or generated name from being overwritten by later saves; renaming leaves
  the chat's place in the list alone.
- The name stays Folio, with its first headline, "Every answer, with its source." Dogear ("Ask your documents. We'll
  mark the page.") and Proof ("Ask anything. Get proof.") were tried and set aside.
- Renamed to **CtrlAsk** (7 November): "Ctrl+F finds words. CtrlAsk finds answers." The headline stays "Every answer,
  with its source." The round "F" mark became a key cap with the Control key's caret (⌃).
- With nothing pinned, the app now searches the whole library, not only the 84 filings. `answer()` takes `library`:
  False (the default, which the eval scripts use, so v1 to v3 and the bank benchmark stay reproducible) or True
  (what the API passes). The library scope asks Haiku to pick from every document with a general selection
  prompt that keeps the filing rules (company, form, period) as one case; unsure, it searches everything. The answer
  profile follows the documents picked, or the ones the search found. Checked on the bank benchmark's 589 committed
  questions, all asked with nothing pinned: the general picker chose the right document for 409/414 filing questions
  (98.8%, against 408/414 for the filing picker over the filings alone) and 174/175 upload questions (99.4%). The
  check cost $1.19, more than expected, because the filing picker's replies were not in the cache.
- A quieter, more bookish finish, chosen change by change from a before-and-after review. Kept: answers set in
  Newsreader at 18 px (the sans stays for controls, tables and data); headings inside answers in italic serif,
  sentence case; the mark is an italic F in a double brass ring, also the favicon; the library shows each document's
  first page as its thumbnail and shows row actions on hover (a pinned document keeps its badge); a faint paper grain
  under the conversation; a slightly larger, balanced question headline and a brass text selection. Tried and
  reverted: citations as raised footnote numerals (the bubbles stay), the first screen's suggestions as a contents
  list with dot leaders (the cards stay), and hairline source cards (the original cards stay).
- New chat now starts with nothing pinned (it used to carry the previous chat's pins over). The F is centred in its
  ring: measured at 4x, the italic F's ink sat 2.25 px high, so the mark has 4.5 px of top padding.
- Library categories. One optional category per document, in a `category` column (applied at API start-up, so an
  older database gains it; re-indexing a document keeps it), set with PATCH /documents/{id}. One category rather
  than tags: it reads as a filter row and needs no tag management. The library shows each category as a chip with its
  count, plus "No category"; a typed name that matches an existing category in any case joins it. Filings can be
  categorised too; nothing in retrieval reads the column.
- The library's 124 documents were given categories (6 November 2026): the 40 uploads by subject (AI and machine
  learning 8, computing and engineering 7, law and government 8, economics, finance and tax 5, science and health 5,
  security and standards 3, careers 2, literature 1, test documents 1) and the 84 filings by industry, prefixed
  "Filings ·" so they sort together (retail and consumer 18, industrials and aerospace 13, food and beverage 12,
  technology 11, financial services 8, healthcare 8, media and telecom 5, hotels and casinos 5, utilities 4). By
  industry rather than form type, because 64 of the 84 are 10-Ks and the form is already in every title. With 19
  chips the category row scrolls sideways: arrows and faded edges show where more are hidden, and a mouse wheel
  scrolls it.
- A simplification pass over the uncommitted work (a "ponytail" review): about 130 lines fewer, with no change a user
  would notice except fixes. The front end uses the platform where it hand-rolled things (native lazy images in the
  reader, real radio buttons for the system switch, CSS @starting-style for entry animations, matchAll in lib.js),
  shares one request() helper, one showChat() and one keepInput(), and drops dead code (unused icons, tokens and rules,
  an unused option and parameters). The palette and library stay as they were rather than becoming <dialog>s: a
  modal dialog would leave toasts visible but unclickable above it. On the Python side: one shared test client
  fixture, no lazy schema setup in rag/conversations.py (the API applies the schema at start-up), `answer(...,
  library=True)` in place of a scope string, a pydantic pattern for empty chat names, and DELETE ... RETURNING in
  ingest/load.py. Fixed on the way: the suggestion cards' hover lift never showed, and with many sources the loupe's
  Whole page and Read buttons were pushed out of view.


## v4: all 150 FinanceBench questions, a 1,371-page document, and general fixes (9 November 2026)

- A 1,371-page datasheet (RP2350, 2,213 tables) took 102 minutes to index on the M2 Pro and peaked at 4.0 GB. It
  exposed a quadratic step: `TableItem.export_to_markdown(doc)` builds a whole-document serializer per table, 15 of the
  18 indexing minutes. The adapter now builds one per document; output byte-identical (`eval/long_doc_rp2350/`).
- All 150 public FinanceBench questions in one run (`eval/financebench150.py`), nothing pinned over the 84 filings:
  126/150 (84.0%) for v3. Reading the 24 misses found one general bug: `llm.parse_json` dropped any reply holding two
  JSON objects (an answer, then the model's correction), which sent the Adobe FY2022 question to Adobe's 2015-2017
  filings. A reply that parsed before parses the same way; one that failed now gives its last complete value.
- v4 answer changes, each from a miss but general: lead with a figure the evidence states over one you would compute
  (JPMorgan's reported TBVPS, J&J's stated guidance); for filings, answer over every item that fits the question
  instead of a narrower subset (JPMorgan's Corporate segment, Pfizer's acquisitions), take the reported TBVPS and
  common equity for liquidation value, and answer for the fiscal period the evidence covers when a label fits two;
  system C appends the page before and after each evidence page at the lowest priority, so they only fill budget the
  ranked evidence left (American Express's regions on p155 between hits on p154 and p157).
- Tried and narrowed: the "answer over every item" rule in the shared answer prompt made answers on general documents
  add scope remarks the grader read as unsupported (faculty documents 46 -> 44, the same verdicts in 3 of 3 uncached
  regrades), so it moved into the filings rules. The FILINGS answer-prompt hash in tests/test_profiles.py changed.
- Results, v4 (system C), strict judge: FinanceBench 132/150 (88.0%) over the shared corpus, 135/150 (90.0%) with each
  filing pinned; RP2350 48/50 (was 47), faculty documents 47/49 (was 46), nothing that was right turned wrong on
  either. All 150 FinanceBench questions have now been read, so FinanceBench is a development set from here on.
- Answer-key review (`eval/financebench_adjudication.json`, scored by `eval/financebench_adjudicate.py`): 16 questions
  where the gold answer contradicts the filing (5, including 3M's rounding and Pfizer's 700/9), uses one of several
  standard definitions (7) or reads an ambiguous question one way (4); each with an accepted alternative written from
  quotes checked against the page text. Same answers, same judge, same denominator: 144/150 (96.0%) shared, 147/150 (98.0%) pinned.
  Proposed by Claude, to be confirmed by a human reviewer; always quoted next to the strict score. Not credited: CVS
  capital intensity (opposite judgement), MGM "Adjusted EBIT" (undefined in the release), Best Buy "stores" read as
  Best Buy-branded stores.

## The app: check an answer against the document (21 November 2026)

- **Why:** the brief was a more premium app with more useful features "according to the point of the app". The point
  is that an answer can be checked against its source, so every addition serves that: reading the document, seeing
  how an answer was found, and taking an answer elsewhere with its sources. Nothing here calls a model, so none of it
  costs anything to use, and the pipeline and its prompts are untouched (the evaluated numbers still describe it).
- **Contents.** The reader lists the document's section tree: the PageIndex-format tree the tree search reads, with
  the summaries written at indexing. `GET /documents/{id}/outline` sends it trimmed (title, pages, the first 240
  characters of each summary) and gzipped: the RP2350 datasheet has 5,980 sections and 1.2 MB of outline before
  compression. The app draws only the sections that are open, and marks where the reader is as it scrolls.
- **Find.** `GET /documents/{id}/search` looks for exact words in the page text the tree search reads
  (`pages.markdown`), block by block, so a hit has the block's box and is marked on the page like a citation. The
  typed words become one pattern (escaped, spaces matching any white space) used by Postgres to pick pages and by
  Python to pick blocks; the block tags are never matched. It is not a second way to ask: it finds words, at once.
- **How it was found.** `/chat` already returned the route, the gate's score, the shortlist and the first ten pages
  read; the app now shows them as a trail under the answer, with what the answer cites and whether every citation was
  in the pages read (`in_context`). The app also records what was pinned when a question was asked (`result.scope`
  in the saved chat), so the trail can say "the pinned document" or "chose from the whole library"; answers saved
  before this say "Documents it used".
- **Copy, export, print.** An answer copies with its numbered sources; a chat exports as Markdown (copied or
  downloaded) and prints as a plain document through a print stylesheet. All in the browser.
- **Ask again** repeats a question with another of the three systems. It sets the system for that chat only, not the
  saved preference.
- **A brief for a pinned document** replaces the first screen's suggestions: cover, description, top sections,
  starting questions. With several pinned, the documents and questions that span them.
- **Page images.** Small ones (`?w=`, JPEG at 120, 240 or 480 px, cached in the API process) for covers and for the
  small page on each source card, which marks where the cited passage is: the library used to load a full 200 KB page
  for every 40-pixel thumbnail. A page address that carries when the document was added (`?v=`, from the new `added`
  field of `GET /documents`) may be kept by the browser for a week; without it nothing changes. The version matters
  because an upload removed and added again under the same name gets the same id.
- **Smaller things:** chats listed by day; a menu component (copy, ask again, export); `?` lists the shortcuts; an
  arrow back to the latest answer; seconds elapsed while an answer is found; "1 page", not "1 pages". Fixed on the
  way: the page was one pixel taller than the window (a hidden label), so it shifted up when a question scrolled
  into view.
- **Left as decided on 6 November:** no line under the first screen's headline, no keyboard tips there, no visible
  chat title in the top bar, no arrows on suggested questions. A first draft of this pass had brought versions of all
  four back; they were taken out again.
- **Checked in a real browser** (headless Chromium at 1440, 1180 and 390 px, and the print layout): every feature
  above, the menus and Escape order by keyboard, a scripted answer (no model called) for the live status, the recorded
  scope and the trail, and the contents of the 1,371-page datasheet. `tests/test_reader.py` covers the three routes;
  `ui/web/lib.test.mjs` covers the grouping, the trail's wording, the place of a page in the outline and the export.
- **Not done:** suggested follow-up questions (they would need a model call per answer, or a change to the answer
  prompt the evaluation measured), dark mode, sign-in.

## Speed: what the time is spent on, and two small changes (4 December 2026)

- **How it was measured.** The [fast-anything](https://github.com/EL4CTEO/fast-anything) profiler (scan only: it ports
  pure functions that take at least 2% of a run to Rust) on three workloads, plus timings of each step: answering
  (30 FinanceBench questions replayed from the reply cache with live calls blocked, so nothing was spent), indexing
  after the parse (two real uploads, no database writes), and the reader routes. No function of the project's own
  takes 2% of any workload, so nothing qualifies for a port: the time is the model API, PyTorch models and the
  database.
- **Where the time goes.** An answer takes about 11 s for one user and 15 s under load (the uncached measurements in
  the README); about 2 s of it is local work, most of it the reranker (60 passages of about 500 tokens through
  bge-reranker-base, already on the GPU). A first draft of this entry said 26 s for a deep answer: that came from
  version-1 runs of 1 and 2 November and was wrong for the current system. In the app on 4 December, the first
  question after a restart took 60 s: 41 s of model calls (one tree-search call alone took 20 s) and about 17 s before
  the first model call, most likely loading PyTorch and the models on a machine short of memory, which the API now
  does at start. Indexing is 40 to 87% Docling's parse; on table-heavy PDFs about 92% of that
  is TableFormer, which Docling keeps off the GPU on purpose ("until we know why it makes things slower"). After the
  parse, an 88-page manual takes about 10 s, mostly chunking and embeddings; the adapter takes 0.07 s. Find, Contents
  and thumbnails answer in under 0.2 s on the 1,371-page datasheet.
- **Changed: database connections are reused.** `rag.db.connect` opened a connection and registered the pgvector type
  for every query (11 ms on a quiet machine, 27 ms on a busy one, against about 1 ms for a query on an open
  connection; a question makes about 13). It now lends one from a small pool (up to 8 kept), committing or rolling
  back each block as before; a connection idle for more than 5 s is checked before it is lent, so a database restart
  costs nothing but a reconnect, and a forked process never uses its parent's sockets. Written in `rag/db.py` rather
  than adding psycopg_pool. Measured question by question (each run both ways, the order alternating): 0.10 s saved
  per question, faster in 27 of 30. Tests: `tests/test_db.py`.
- **Changed: the models load when the API starts.** In the background (`PRELOAD_MODELS`, on by default; off in the
  test suite), under the pipeline's model lock, so a question that comes meanwhile waits instead of loading a second
  copy. On a fresh API: answering 1.8 s after start either way; the first question took 1.7 s with it and 10.6 s
  without. Tests: `tests/test_warm_up.py`.
- **Tried and not changed.** Docling with 6 or 8 threads instead of its 4: the same output, but no reliable gain (a
  13-page paper about 1 s faster, a table-heavy report unchanged, the 88-page manual a little slower; the machine was
  under heavy memory pressure for the repeat runs). The reranker on the CPU: 4.5 times slower. Batch sizes: within
  run-to-run noise. Half precision: about 6% faster, but it changed the 12 passages kept in 2 of 30 questions.
  Anything that cuts the reranker's work (fewer candidates, shorter passages, a smaller model) changes retrieval
  settings the evaluation tuned, so it would need the evaluations rerun.
- **Not done:** a long-lived indexing worker. Each upload starts a new process that loads Docling's and the embedding
  models again, so even a 2-page PDF takes about 16 s; a worker would roughly halve small uploads, at the cost of the
  isolation the one-process-per-upload design chose (Docling is memory heavy).


## Suggestions wait in the box, and smaller touches (20 December 2026)

- **Requested:** choosing one of the first screen's four suggestions asked it at once. It now puts the question in the
  box and pins its document, and nothing is sent until the send button (or Enter) is pressed. The brief's "Start with"
  lines and the reader's "ask about this section" work the same way. The question is written into the box quickly
  (about half a second, at once with reduced motion; a key pressed meanwhile finishes it), the caret is left at its
  end, and the send button gives one brass ring to show it is waiting. If something was already typed, a toast offers
  **Undo**, which brings back the typed text and what was pinned.
- **The card becomes the brief.** Where the browser has view transitions (Chrome, Safari 18), the chosen card's cover
  moves into the brief's cover while the box stays still; elsewhere the brief rises in as before. The brief's contents
  and larger cover are fetched when a card is hovered, focused or pressed, so the brief is usually complete when it
  appears (the transition waits at most 350 ms for it).
- **Smaller touches:** a question typed in a new chat survives a reload, with its pins (cleared when it is asked or on
  New chat); ↑ in an empty box brings back the chat's last question to change and ask again; a PDF can be pasted as
  well as dropped; the tab's title says "Answering…" and then "Answer ready" while the tab is in the background;
  a notice shows when the API stops answering for two checks in a row (then checked every 3 s) and when it is back,
  and the library and chats are fetched again then; an answer's sources come in one by one when it arrives; only a
  question not already on screen rises in, so a redraw no longer replays every question's entrance; the send button
  grows into place as a question is typed; toasts can carry one action, and a long title no longer pushes the close
  button off the screen.
- **Left as decided on 6 November:** no line under the headline, no keyboard tips on the first screen, no arrows on
  the suggestion cards. The new ↑ shortcut is listed under `?` only.
- **Checked** in headless Chromium at 1440 and 390 px: a card and a starter line fill the box with no `/chat` request,
  the draft comes back after a reload with its pin, Undo restores text and pins, ↑ recalls the last question, no
  console errors. 256 tests pass.
