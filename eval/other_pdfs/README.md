# Round 2: 26 other documents

- `sources.json`: where each PDF came from (the PDFs themselves are not in git) and its document id.
- `questions.json`: the 232 questions with their regex answer keys. `must` patterns must all match a correct answer,
  `evid` matches the supporting sentence in the document, `absent` proves a negative question is unanswerable, `forbid`
  is the planted text of the prompt-injection handbook.
- `results.json`: the summary of the run (per system, question kind, document group and document), the
  same-filings-two-profiles comparison, the clean indexing times and the frozen v3 re-run.

How it was run: each PDF was uploaded through `POST /upload` and asked about pinned (`doc_filter`) with systems A, B and
C; answers were graded by the keys and every miss was read by hand. See "Results beyond filings" in the main README.
