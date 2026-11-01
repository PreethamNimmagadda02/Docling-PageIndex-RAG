# Results — tune split

| System | n | Accuracy | Lookup | Analysis | Page recall@5 | Router acc. | Deep share | Cost/q | p50 s | p95 s |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 47 | 57.4% | 65.0% (n=20) | 51.9% (n=27) | 63.8% | – | – | $0.0020 | 9.4 | 21.0* |
| B | 47 | 76.6% | 90.0% (n=20) | 66.7% (n=27) | 74.5% | – | – | $0.0039 | 6.6 | 15.7* |
| C | 47 | 78.7% | 90.0% (n=20) | 70.4% (n=27) | 85.1% | 83.0% | 66.0% | $0.0044 | 10.1 | 23.4* |


\* latency includes cached LLM calls (use run_eval --no-cache for real latency).

## Paired bootstrap (95% CI, 10,000 resamples)

| Difference | Subset | n | Δ accuracy | 95% CI |
|---|---|---|---|---|
| B − A | all | 47 | +19.1 pts | [+4.3, +34.0] |
| B − A | lookup | 20 | +25.0 pts | [+10.0, +45.0] |
| B − A | analysis | 27 | +14.8 pts | [-7.4, +37.0] |
| C − A | all | 47 | +21.3 pts | [+6.4, +36.2] |
| C − A | lookup | 20 | +25.0 pts | [+10.0, +45.0] |
| C − A | analysis | 27 | +18.5 pts | [-3.7, +40.7] |
| C − B | all | 47 | +2.1 pts | [-4.3, +8.5] |
| C − B | lookup | 20 | +0.0 pts | [+0.0, +0.0] |
| C − B | analysis | 27 | +3.7 pts | [-7.4, +14.8] |

Judge hand-check: not yet filled (eval/handcheck.csv).

Page recall@5: share of questions whose gold evidence page (in the gold filing) is among the first 5 retrieved pages. Fast path: pages of the reranked chunks in rank order. Deep path: pages the tree agent cited as evidence, documents in shortlist order.
