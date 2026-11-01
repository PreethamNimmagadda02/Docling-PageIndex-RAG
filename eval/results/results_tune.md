# Results — tune split

| System | n | Accuracy | Lookup | Analysis | Page recall@5 | Router acc. | Deep share | Cost/q | p50 s | p95 s |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 47 | 55.3% | 65.0% (n=20) | 48.1% (n=27) | 55.3% | – | – | $0.0013 | 8.5 | 31.2* |
| B | 47 | 72.3% | 85.0% (n=20) | 63.0% (n=27) | 72.3% | – | – | $0.0065 | 17.1 | 38.9* |
| C | 47 | 74.5% | 90.0% (n=20) | 63.0% (n=27) | 76.6% | 78.7% | 68.1% | $0.0056 | 13.8 | 31.3* |


\* latency includes cached LLM calls (use run_eval --no-cache for real latency).

## Paired bootstrap (95% CI, 10,000 resamples)

| Difference | Subset | n | Δ accuracy | 95% CI |
|---|---|---|---|---|
| B − A | all | 47 | +17.0 pts | [+2.1, +31.9] |
| B − A | lookup | 20 | +20.0 pts | [+0.0, +40.0] |
| B − A | analysis | 27 | +14.8 pts | [-3.7, +33.3] |
| C − A | all | 47 | +19.1 pts | [+4.3, +34.0] |
| C − A | lookup | 20 | +25.0 pts | [+10.0, +45.0] |
| C − A | analysis | 27 | +14.8 pts | [-3.7, +33.3] |
| C − B | all | 47 | +2.1 pts | [-4.3, +8.5] |
| C − B | lookup | 20 | +5.0 pts | [+0.0, +15.0] |
| C − B | analysis | 27 | +0.0 pts | [-11.1, +11.1] |

Judge hand-check: not yet filled (eval/handcheck.csv).

Page recall@5: share of questions whose gold evidence page (in the gold filing) is among the first 5 retrieved pages. Fast path: pages of the reranked chunks in rank order. Deep path: pages the tree agent cited as evidence, documents in shortlist order.
