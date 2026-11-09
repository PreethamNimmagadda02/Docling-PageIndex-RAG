# Faculty documents: administration, evaluation and funding (7 November 2026)

Ten public documents of the kinds an IIT department works with, tested the same way as the
[bank benchmark](../bank_benchmark/README.md): up to 5 questions per document (3 semantic, 2 reasoning) written by
`gen_questions.py` from pages sampled across the document, every evidence quote checked by code against its page, asked
through system C (CtrlAsk, routed) with the document pinned, and graded against the gold answer by `judge_bank.py`.

| Category | Documents (pages) | Right |
|---|---|---|
| Academic administration | IIT (ISM) UG Manual (88), Ph.D. Manual 2022-23 (47), Statutes to Dec 2024 (18), Faculty Handbook (86) | **18 / 19** |
| Evaluation & accreditation | NAAC Simplified University Manual, 2023 draft (93); NBA SAR format, UG Engineering Tier I, GAPC v4.0 (62); IIT (ISM) NIRF 2025 data, Engineering (21) | **14 / 15** |
| Research funding | DST INSPIRE Faculty post-offer guidelines 2025 (7); INSPIRE Faculty call 2025 (4); DBT Ramalingaswami Re-entry Fellowship guidelines 2024-25 (3) | **14 / 15** |
| **All** | 10 documents, 429 pages | **46 / 49** |

The UG Manual got 4 questions (the fifth copied 6 or more words from its page and was dropped, as in the benchmark).
Routing: 36 fast, 12 deep, 1 fast then deep. Answers cost $0.117 (49 questions); writing the questions $0.244 and
grading $0.147. Sources and download addresses are in `sources.json`.

## The three misses, read by hand

| Document | What happened | Kind |
|---|---|---|
| NIRF 2025 data | Named the right professor and figure (484 months of experience) but missed a second professor tied at 484 | Real miss: incomplete |
| Faculty Handbook | Found the rule (physical verification of stores must not be done by the store-holding authority) and the officer's title, but said the handbook gives no reason for the rule; the gold answer inferred one | Arguable: the answer is faithful to the text |
| INSPIRE post-offer guidelines | A candidate submits the Ph.D. certificate after 2 months: the answer read the joining clause as leaving about 1 month; the gold reads a fresh 3-month Offer Letter | Arguable: the clause can be read two ways |

The raw numbers are the ones to quote.

After the v4 fixes (9 November 2026): 47/49 (`runs_v4b/`); the Faculty Handbook stores-verification question is now
right, nothing that was right turned wrong. `runs_v4/` is the version whose general-prompt rule cost two answers and
was narrowed (see `docs/decisions.md`, v4).

## Caveats

- Small samples: 15 to 19 questions per category, so one question moves a category by 5 to 7 points. No intervals are given.
- The NAAC manual is the 2023 draft (a copy hosted by dbrau.ac.in) and the NBA SAR format a copy hosted by gmu.ac.in;
  the other eight are from the issuing bodies' own sites. An ANRF call could not be downloaded (the portal refused).
- One run per question, written and graded by the same model family as the benchmark; only the misses were read by hand.

Rerun (needs the API on :8077 and the documents indexed):

    PYTHONPATH=$PWD uv run python eval/bank_benchmark/gen_questions.py eval/faculty_docs/questions.jsonl --docs <ids from sources.json>
    PYTHONPATH=$PWD uv run python eval/bank_benchmark/run_bank.py eval/faculty_docs/questions.jsonl eval/faculty_docs/runs C
    PYTHONPATH=$PWD uv run python eval/bank_benchmark/judge_bank.py eval/faculty_docs/questions.jsonl eval/faculty_docs/runs C
    uv run python eval/faculty_docs/tally.py
