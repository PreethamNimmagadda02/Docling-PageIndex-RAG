# Bank benchmark: 5 questions on every document (4 November 2026)

Every document in the bank (the 84 evaluation filings and 38 uploaded PDFs, 14,710 pages) got up to 5 questions: 3
**semantic** (a paraphrase of an idea, cause, definition or stance; no phrase of 4 or more words copied from the page)
and 2 **reasoning** (a calculation, comparison, ordering, or two facts combined). 599 questions in all (11 documents got 4:
the other question failed a check twice). Systems A, B and C were asked all of them and graded against the gold answer.

## How it was made

| Step | What | Script |
|---|---|---|
| Write | Sonnet 5.5 reads 5 pages sampled across the document and writes the questions, gold answers and verbatim evidence quotes. Code keeps a question only if every quote is on the page it names, and drops a semantic question that shares 6 or more consecutive words with its evidence (11 questions failed these checks: 9 for shared words, 2 for a quote not on the page, and the model was asked again). | `gen_questions.py` |
| Ask | The real pipeline, in process. **Filings are asked unpinned**, so document selection is tested; every other document is pinned (a question with nothing pinned searches only the filings). | `run_bank.py` |
| Grade | Sonnet 5.5 against the gold answer and the evidence quotes. | `judge_bank.py` |
| Measure | Accuracy with 95% intervals that resample whole **documents** (the 5 questions of one document are not independent), page recall, citations, routing, cost, latency. | `analyze_bank.py` |

Page recall counts a question as retrieved when one of its gold pages is among the pages the system gave the answer
model (for B, the pages its agent returned). Files: `questions.jsonl`, `runs/{A,B,C}.judged.jsonl.gz` (every answer,
citation, trace and verdict), `results.json` (all the numbers), `review_C_misses.txt` (the 16 misses of C, read by hand).
Questions and answers about the owner's own resume and a job description (10 questions) are left out of the files here;
the totals include them.

## Results

| | A · vector | B · tree | C · routed |
|---|---|---|---|
| **Accuracy** (of 599) | 92.3% [90.2, 94.5] | 93.8% [91.7, 95.8] | **97.3% [96.0, 98.5]** |
| Gold page among the pages given to the answer model | 93.8% | 83.5% | **96.7%** |
| Gold page in the first 5 pages | 88.5% | 83.5% | 84.0% |
| All gold pages present | 93.7% | 83.0% | 96.7% |
| Gold page cited in the answer | 92.2% | 83.3% | 95.2% |
| Answers with a citation / citations that were in the retrieved context | 99.8% / 99.4% | 99.8% / 99.9% | 99.8% / 99.3% |
| Accuracy when the gold page was given / when it was not | 96.6% (562) / 27.0% (37) | 99.6% (500) / 64.6% (99) | 98.4% (579) / 65.0% (20) |
| Cost per question | $0.0023 | $0.0043 | $0.0044 |
| Tokens per question | 19,198 | 46,944 | 44,911 |
| Latency p50 / p95 (see the caveat) | 9.2 s / 62.7 s | 8.3 s / 16.2 s | 15.1 s / 32.3 s |
| Errors / grader failures | 0 / 0 | 0 / 0 | 0 / 0 |

Paired differences on the same 599 questions (documents resampled): **C − A = +5.0 points [+3.2, +7.0]** (C alone right
on 33, A alone on 3); **C − B = +3.5 [+1.2, +5.8]** (33 and 12); B − A = +1.5 [−1.3, +4.3] (not distinguishable: 42 and 33).

| Accuracy by | A | B | C |
|---|---|---|---|
| Semantic (355) / reasoning (244) | 92.1% / 92.6% | 93.2% / 94.7% | 96.9% / 98.0% |
| Filings, asked unpinned (414) | 91.3% | 94.2% | 96.9% |
| Other documents, pinned (185) | 94.6% | 93.0% | 98.4% |
| Up to 10 pages (70) / 11-50 (99) | 98.6% / 92.9% | 100% / 92.9% | 100% / 96.0% |
| 51-150 pages (240) / over 150 (190) | 91.7% / 90.5% | 92.5% / 93.7% | 97.1% / 97.4% |

**Document selection** (414 unpinned filing questions): the selector named the right filing on 98.6% (408), named nothing
on 0.7% (3), and named another filing on 3 (a quarterly release instead of the 8-K, and so on). All three systems share it.

**Routing in C:** fast path 226 questions (37.7%), 96.0% right, $0.0025 each; deep 354 (59.1%), 98.3%, $0.0055;
fast then deep 19 (3.2%), 94.7%, $0.0052. The gate let through all 9 fast-path misses (scores 0.80 to 0.96).

**How the misses look** (by a loose text match for "the evidence does not say"). A: 46 misses, 38 of them such refusals; B: 37, 21 of those; C: 16, 8 of those.
Finding the right page decides most of it: with it all three answer 97 to 100% right, without it A 27% and B and C 65%.
Most misses of A and B never had the right page (27 of 46, 35 of 37); most of C's did have it (only 7 of 16 did not).

## Reading the 16 misses of C by hand

| Kind | Count | Questions |
|---|---|---|
| The right page was never retrieved, and the answer says so or is wrong | 6 | MGM 2020 leverage test, J&J 8-K Q1/Q2 earnings, Microsoft Software Assurance, PepsiCo 2021 legal matters, PepsiCo credit agreement (regulatory change), Ulta inflation |
| The page was in context but the answer missed or got it wrong | 4 | J&J Kenvue stake, the GW150914 introduction, PepsiCo credit agreement uses, Nike tax rate (wrong direction) |
| Doubtful question, gold answer or grading; the answer is defensible | 6 | 3M equity (total vs 3M-only), MGM Macau premium (36 M MOP is right, the extra floor sentence was graded as hedging), RFC 9293 reset (the gold quotes one passage, the state machine says CLOSED), CSC321 (the gold adds a step the slide does not state), CVS (the administering committee is not in the gold's own evidence quote), Nike (39% and 62.3% match the gold to rounding, but the answer said the filing gives no U.S. figure) |

If the six doubtful ones were accepted C would be 98.3%. A and B were not reviewed this way, so that figure is not
comparable with theirs; **97.3% is the number to quote.**

## Caveats

- **The questions and the grader are the same model family** (Sonnet 5.5 writes, grades; Haiku 5.5 answers). The
  quotes are checked by code, but the gold answers were not checked by hand, only C's misses were read. The grader is
  strict about hedging and about "the document does not say".
- **Page recall is a floor.** The same passage often appears on two pages (the discussion and the notes). A system that
  read the other page is counted as a miss: B answered 64 of its 99 "gold page not given" questions correctly, C 13 of
  20, A 10 of 37. This is why B's recall is 83.5% while its accuracy is 93.8%.
- **Latency is not clean.** Questions ran 3 to 5 at a time, the API gateway rate-limited bursts (C's first pass lost 175
  questions to HTTP 429 and was re-run), and A's pass took 6.5 hours of wall clock because it was waiting on the
  limiter (the laptop may also have slept). Read the p50s as rough and A's p95 as contaminated. Cost and tokens are
  not affected.
- **One run per question**, so a rerun can differ a little (the answer model samples).
- **The questions are made from 5 pages per document.** They cover the document's body but not every part, and the
  semantic questions are about passages a model found worth asking about.
- **What it does not measure:** unanswerable questions (every question here has an answer), and multi-document
  questions.

## Cost

About $11 of API spend (the global counter went from about $20.9 to $32.0): $2.95 to write the questions, $6.57 for the three
systems' answers (the failed first pass of C is in the spend, not in this figure), $4.44 for grading.

Rerun: `PYTHONPATH=$PWD uv run python eval/bank_benchmark/gen_questions.py out.jsonl`, then `run_bank.py questions out_dir A|B|C`,
`judge_bank.py`, `analyze_bank.py questions out_dir results.json` (needs the API on :8077 for page counts).
