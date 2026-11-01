# Results — report split

| System | n | Accuracy | Lookup | Analysis | Page recall@5 | Router acc. | Deep share | Cost/q | p50 s | p95 s |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 47 | 38.3% | 52.4% (n=21) | 26.9% (n=26) | 40.4% | – | – | $0.0012 | 8.6 | 26.3 |
| A-norerank | 47 | 34.0% | 52.4% (n=21) | 19.2% (n=26) | 44.7% | – | – | $0.0013 | 7.7 | 22.7 |
| B | 47 | 53.2% | 52.4% (n=21) | 53.8% (n=26) | 61.7% | – | – | $0.0064 | 25.5 | 45.0* |
| C | 47 | 53.2% | 57.1% (n=21) | 50.0% (n=26) | 59.6% | 85.1% | 74.5% | $0.0052 | 31.9 | 57.2* |


\* latency includes cached LLM calls (use run_eval --no-cache for real latency).

## Paired bootstrap (95% CI, 10,000 resamples)

| Difference | Subset | n | Δ accuracy | 95% CI |
|---|---|---|---|---|
| B − A | all | 47 | +14.9 pts | [+2.1, +27.7] |
| B − A | lookup | 21 | +0.0 pts | [-19.0, +19.0] |
| B − A | analysis | 26 | +26.9 pts | [+11.5, +46.2] |
| C − A | all | 47 | +14.9 pts | [+2.1, +27.7] |
| C − A | lookup | 21 | +4.8 pts | [-9.5, +19.0] |
| C − A | analysis | 26 | +23.1 pts | [+3.8, +42.3] |
| C − B | all | 47 | +0.0 pts | [-10.6, +10.6] |
| C − B | lookup | 21 | +4.8 pts | [-9.5, +19.0] |
| C − B | analysis | 26 | -3.8 pts | [-15.4, +7.7] |
| A − A-norerank | all | 47 | +4.3 pts | [-6.4, +14.9] |
| A − A-norerank | lookup | 21 | +0.0 pts | [-19.0, +19.0] |
| A − A-norerank | analysis | 26 | +7.7 pts | [+0.0, +19.2] |

Judge hand-check: not yet filled (eval/handcheck.csv).

Page recall@5: share of questions whose gold evidence page (in the gold filing) is among the first 5 retrieved pages. Fast path: pages of the reranked chunks in rank order. Deep path: pages the tree agent cited as evidence, documents in shortlist order.
