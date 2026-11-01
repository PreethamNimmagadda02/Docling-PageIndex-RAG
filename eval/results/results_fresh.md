# Results — fresh split

| System | n | Accuracy | Lookup | Analysis | Page recall@5 | Router acc. | Deep share | Cost/q | p50 s | p95 s |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 24 | 62.5% | 66.7% (n=6) | 61.1% (n=18) | 50.0% | – | – | $0.0020 | 10.3 | 29.0 |
| A-v1 | 24 | 50.0% | 33.3% (n=6) | 55.6% (n=18) | 50.0% | – | – | $0.0011 | 8.1 | 22.4 |
| B | 24 | 75.0% | 83.3% (n=6) | 72.2% (n=18) | 75.0% | – | – | $0.0036 | 31.2 | 34.7* |
| B-v1 | 24 | 79.2% | 83.3% (n=6) | 77.8% (n=18) | 62.5% | – | – | $0.0064 | 21.3 | 46.9* |
| C | 24 | 83.3% | 100.0% (n=6) | 77.8% (n=18) | 83.3% | 91.7% | 83.3% | $0.0041 | 29.8 | 31.7* |
| C-v1 | 24 | 70.8% | 66.7% (n=6) | 72.2% (n=18) | 66.7% | 91.7% | 79.2% | $0.0050 | 17.4 | 43.0* |


\* latency includes cached LLM calls (use run_eval --no-cache for real latency).

## Paired bootstrap (95% CI, 10,000 resamples)

| Difference | Subset | n | Δ accuracy | 95% CI |
|---|---|---|---|---|
| B − A | all | 24 | +12.5 pts | [-4.2, +29.2] |
| B − A | lookup | 6 | +16.7 pts | [+0.0, +50.0] |
| B − A | analysis | 18 | +11.1 pts | [-11.1, +33.3] |
| C − A | all | 24 | +20.8 pts | [+0.0, +41.7] |
| C − A | lookup | 6 | +33.3 pts | [+0.0, +66.7] |
| C − A | analysis | 18 | +16.7 pts | [-5.6, +38.9] |
| C − B | all | 24 | +8.3 pts | [+0.0, +20.8] |
| C − B | lookup | 6 | +16.7 pts | [+0.0, +50.0] |
| C − B | analysis | 18 | +5.6 pts | [+0.0, +16.7] |
| A − A-v1 | all | 24 | +12.5 pts | [-4.2, +29.2] |
| A − A-v1 | lookup | 6 | +33.3 pts | [+0.0, +66.7] |
| A − A-v1 | analysis | 18 | +5.6 pts | [-11.1, +22.2] |
| B − B-v1 | all | 24 | -4.2 pts | [-16.7, +8.3] |
| B − B-v1 | lookup | 6 | +0.0 pts | [+0.0, +0.0] |
| B − B-v1 | analysis | 18 | -5.6 pts | [-22.2, +11.1] |
| C − C-v1 | all | 24 | +12.5 pts | [-4.2, +29.2] |
| C − C-v1 | lookup | 6 | +33.3 pts | [+0.0, +66.7] |
| C − C-v1 | analysis | 18 | +5.6 pts | [-11.1, +22.2] |
| C − B-v1 | all | 24 | +4.2 pts | [-8.3, +16.7] |
| C − B-v1 | lookup | 6 | +16.7 pts | [+0.0, +50.0] |
| C − B-v1 | analysis | 18 | +0.0 pts | [-16.7, +16.7] |

Judge hand-check: not yet filled (eval/handcheck.csv).

Page recall@5: share of questions whose gold evidence page (in the gold filing) is among the first 5 retrieved pages. Fast path: pages of the reranked chunks in rank order. Deep path: pages the tree agent cited as evidence, documents in shortlist order.
