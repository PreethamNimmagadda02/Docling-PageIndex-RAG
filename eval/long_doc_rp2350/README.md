# One 1,371-page document: the RP2350 datasheet (9 November 2026)

Can CtrlAsk index a document over 1,000 pages on a laptop, and still answer from it with the right page? The document
is the Raspberry Pi RP2350 microcontroller datasheet: 1,371 A4 pages, 11.1 MB, revision RP-008373-DS-3, from
datasheets.raspberrypi.com. It is mostly register tables (2,213 tables), so it is hard both to parse and to search:
thousands of near-identical rows ("reset value 0x0") that differ only by register name.

## Indexing

Run as a normal upload job (`python -m ingest.upload`) on an M2 Pro with 16 GB RAM, after staging the PDF with the
300-page upload limit raised (`stage_big_pdf.py`, `UPLOAD_MAX_PAGES=1500`).

| Step | Time | Notes |
|---|---|---|
| Parse (Docling: layout, tables, page images) | 23.6 min | 412 MB of parsed JSON; 20,229 blocks |
| Section tree, chunks, embeddings, load | 18.3 min | **15 min of it was a bug, now fixed (below)**; about 3 min without it |
| Section summaries (Haiku) | 60 min | 3,499 calls (2,481 more sections are headings with nothing under them), $0.59; held to ~58 calls a minute by the API's rate limit; 78 skipped while the API was busy were filled in by a 1-minute rerun |
| **Total** | **101.7 min** | about 86 min with the fix; peak memory **4.0 GB** |

Result: 5,980 sections in the tree, 6,705 search chunks, every page searchable and citable.

**The bug the test found.** The adapter turned each table into Markdown with `TableItem.export_to_markdown(doc)`. That
call builds a fresh `MarkdownDocSerializer` for the whole document every time, and each new serializer scans every
item of the document before writing one table. The cost is tables × items: 0.4 s a table here, 15 minutes for 2,213
tables, but only seconds for the earlier documents (300 pages or fewer, 15 to 43 tables), so it never showed. The adapter
now builds one serializer per document (`ingest/adapter.py`). Same text, byte for byte, on a sample of 8 of the
datasheet's tables and on the full adapter output of three earlier table-heavy documents (IRS 1040 instructions, Dietary Guidelines, Bash manual),
which the adapter now processes 5 to 18 times faster.

## Questions: 50, at four levels

Written by `gen_levels.py` from the indexed page text, by Sonnet, then checked three ways before a question is kept:
every evidence quote must be on its page word for word; a semantic question must not share a run of 6 or more words with
its evidence (the bank benchmark's check, so keyword matching cannot find it); and a second Sonnet call re-reads the
evidence pages, works the answer out itself, and rejects a wrong gold answer or a question with more than one defensible
answer (it rejected 6 of 56).

| Level | Count | What it asks | Example |
|---|---|---|---|
| 1. Lookup | 10 | one fact on one page, in the datasheet's own terms | minimum VOH at IOVDD = 3.3 V (2.62 V) |
| 2. Semantic | 15 | one fact asked in other words | "what happens if both cores try to take the same hardware lock in the same cycle?" |
| 3. Reasoning | 15 | a calculation, comparison or condition check | SPI bit rate at 120 MHz, CPSDVSR 4, SCR 14 (2 MHz), and is CPSDVSR 4 allowed? |
| 4. Multi-hop | 10 | one fact from each of two places at least 100 pages apart | the bootrom's default crystal (p. 346) against the supported range (p. 471) and the pin table (p. 1339) |

Levels 1 to 3 come from ten equal stretches of the document; each multi-hop question starts from a different stretch and
pairs it with far pages sharing its rare identifiers (register, signal and block names). Two multi-hop questions are
weaker than the rest: hop7 joins two unrelated facts ("Separately, ...") and hop3 asks three things at once.

## Results

Every question asked to all three systems with the document pinned, graded by `judge_bank.py` (Sonnet) against the
gold answer.

| System | Right | Lookup | Semantic | Reasoning | Multi-hop | Reached a gold page | Reached all | Median | p90 | Cost/question |
|---|---|---|---|---|---|---|---|---|---|---|
| A. Vector only | 45/50 | 10/10 | 14/15 | 15/15 | 6/10 | 46 | 38 | 8.3 s | 12.5 s | $0.0015 |
| B. Tree only | 45/50 | 10/10 | 12/15 | 14/15 | 9/10 | 35 | 30 | 14.4 s | 23.1 s | $0.0044 |
| **C. CtrlAsk (routed)** | **47/50** | 10/10 | **15/15** | 14/15 | 8/10 | **47** | **42** | 17.1 s | 26.9 s | $0.0047 |

CtrlAsk sent 40 questions down the deep path, 9 down the fast path and 1 fast then deep: on a document this long the
router mostly asks for the section tree as well as search. That is why it reaches the most gold pages: search finds
the passage and the tree adds the neighbouring section. Vector-only misses where a question needs a second, far-away page
(multi-hop 6/10); tree-only misses where the right section is one of thousands of look-alike register sections
(semantic 12/15, and the fewest gold pages reached).

**After the v4 fixes (same day):** CtrlAsk 48/50 (lookup 10/10, semantic 15/15, reasoning 14/15, multi-hop 9/10;
`runs_v4b/`). The DMA DREQ question (hop3) is now right; the two misses left are the parity bits, where the datasheet
contradicts itself, and the RMA flag's bit number, whose page is never reached. `runs_v4/` is a version whose
general-prompt rule was narrowed afterwards (see `docs/decisions.md`, v4).

50 questions is a small sample: C beat A on 3 questions and lost on 1, and beat B on 4 and lost on 2. Read it as "all
three hold up at 1,371 pages, CtrlAsk best", not as a measured gap.

## Every miss, read by hand

| Question | A | B | C | What happened |
|---|---|---|---|---|
| part3-2: BOOTSEL with both USB interfaces off | miss | miss | ✓ | A and B never reached p. 341 and said the evidence does not cover it |
| part3-4: OTP parity bits | ✓ | ✓ | miss | **The datasheet contradicts itself**: the overview says 8 parity bits per row, the ECC section says 6 Hamming bits plus 2 bit-repair bits. C quoted both and chose 6; the gold answer says 8. Arguable |
| part7-3: why the I2C master NACKs the last byte | ✓ | miss | ✓ | B gave the reason but said the evidence does not say what the slave does next |
| part10-2: OTP lock bits reserved for bootloaders | ✓ | miss | ✓ | B described a different field (PicoBoot lock state, bits 13:12): wrong |
| part10-3: OTP page 20 lock register | ✓ | miss | ✓ | B named SW_LOCK20 at 0x050, the software lock, instead of PAGE20_LOCK0 at 0xfa8: wrong |
| hop3: DREQ number + QMI windows | miss | ✓ | miss | A and C never reached the DMA DREQ table (p. 1017); both gave the 8 windows and said the DREQ number was missing |
| hop4: default crystal vs pin table | miss | ✓ | ✓ | A never reached p. 346 and could not confirm the typical value |
| hop5: GPIO44 bit positions | miss | ✓ | ✓ | A never reached p. 682 and gave only one of the two bits |
| hop10: RMA flag bit + locked pages | miss | miss | miss | None reached p. 1323 (the bit number); all gave pages 3 to 61 and said the bit was not in the evidence |

CtrlAsk gave **no confidently wrong answer**: of its 3 misses, 2 say plainly which fact was not found (search did not
reach that page) and 1 is a point where the datasheet disagrees with itself, which it flagged. Vector-only's 5 misses
are all of the "not found" kind too. Tree-only gave the only two wrong answers (part10-2, part10-3): look-alike OTP
lock registers.

## Cost

$2.65 in all: questions $1.16 (writing $0.87, verifying $0.29), section summaries $0.59, answers $0.53 (A $0.07, B $0.22,
C $0.23; the tree agent is $0.34 of B's and C's), grading $0.36.

## Rerun

Needs Postgres, MinIO and Redis up and the API key set. Download the PDF, then from the repo root:

    UPLOAD_MAX_PAGES=1500 PYTHONPATH=$PWD uv run python eval/long_doc_rp2350/stage_big_pdf.py rp2350-datasheet.pdf "RP2350 Datasheet"
    PYTHONPATH=$PWD uv run python -m ingest.upload RP2350_Datasheet
    PYTHONPATH=$PWD uv run python eval/long_doc_rp2350/gen_levels.py RP2350_Datasheet "RP2350 Datasheet" eval/long_doc_rp2350/questions.jsonl
    for X in A B C; do
      PYTHONPATH=$PWD uv run python eval/bank_benchmark/run_bank.py eval/long_doc_rp2350/questions.jsonl eval/long_doc_rp2350/runs $X
      PYTHONPATH=$PWD uv run python eval/bank_benchmark/judge_bank.py eval/long_doc_rp2350/questions.jsonl eval/long_doc_rp2350/runs $X
    done
    uv run python eval/long_doc_rp2350/tally.py

Every step is resumable. Answers and grades are cached by prompt, so a rerun of the same questions costs nothing.
