# Results — report split

| System | n | Accuracy | Lookup | Analysis | Page recall@5 | Router acc. | Deep share | Cost/q | p50 s | p95 s |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 47 | 57.4% | 61.9% (n=21) | 53.8% (n=26) | 53.2% | – | – | $0.0019 | 33.4 | 34.5* |
| A-norerank | 47 | 55.3% | 66.7% (n=21) | 46.2% (n=26) | 48.9% | – | – | $0.0020 | 9.5 | 19.4 |
| A-norerank-v1 | 47 | 34.0% | 52.4% (n=21) | 19.2% (n=26) | 44.7% | – | – | $0.0013 | 7.7 | 22.7 |
| A-v1 | 47 | 38.3% | 52.4% (n=21) | 26.9% (n=26) | 40.4% | – | – | $0.0012 | 8.6 | 26.3 |
| B | 47 | 72.3% | 61.9% (n=21) | 80.8% (n=26) | 85.1% | – | – | $0.0041 | 44.7 | 50.0* |
| B-v1 | 47 | 53.2% | 52.4% (n=21) | 53.8% (n=26) | 61.7% | – | – | $0.0064 | 25.5 | 45.0* |
| C | 47 | 85.1% | 85.7% (n=21) | 84.6% (n=26) | 91.5% | 74.5% | 76.6% | $0.0045 | 38.3 | 40.6* |
| C-v1 | 47 | 53.2% | 57.1% (n=21) | 50.0% (n=26) | 59.6% | 85.1% | 74.5% | $0.0052 | 31.9 | 57.2* |


\* latency includes cached LLM calls (use run_eval --no-cache for real latency).

## Paired bootstrap (95% CI, 10,000 resamples)

| Difference | Subset | n | Δ accuracy | 95% CI |
|---|---|---|---|---|
| B − A | all | 47 | +14.9 pts | [-2.1, +31.9] |
| B − A | lookup | 21 | +0.0 pts | [-28.6, +23.8] |
| B − A | analysis | 26 | +26.9 pts | [+7.7, +46.2] |
| C − A | all | 47 | +27.7 pts | [+14.9, +40.4] |
| C − A | lookup | 21 | +23.8 pts | [+9.5, +42.9] |
| C − A | analysis | 26 | +30.8 pts | [+15.4, +50.0] |
| C − B | all | 47 | +12.8 pts | [+4.3, +23.4] |
| C − B | lookup | 21 | +23.8 pts | [+9.5, +42.9] |
| C − B | analysis | 26 | +3.8 pts | [+0.0, +11.5] |
| A − A-norerank | all | 47 | +2.1 pts | [-6.4, +10.6] |
| A − A-norerank | lookup | 21 | -4.8 pts | [-19.0, +9.5] |
| A − A-norerank | analysis | 26 | +7.7 pts | [+0.0, +19.2] |
| A − A-v1 | all | 47 | +19.1 pts | [+6.4, +31.9] |
| A − A-v1 | lookup | 21 | +9.5 pts | [-9.5, +28.6] |
| A − A-v1 | analysis | 26 | +26.9 pts | [+11.5, +46.2] |
| B − B-v1 | all | 47 | +19.1 pts | [+4.3, +34.0] |
| B − B-v1 | lookup | 21 | +9.5 pts | [-19.0, +33.3] |
| B − B-v1 | analysis | 26 | +26.9 pts | [+11.5, +46.2] |
| C − C-v1 | all | 47 | +31.9 pts | [+19.1, +46.8] |
| C − C-v1 | lookup | 21 | +28.6 pts | [+9.5, +47.6] |
| C − C-v1 | analysis | 26 | +34.6 pts | [+15.4, +53.8] |
| C − B-v1 | all | 47 | +31.9 pts | [+19.1, +44.7] |
| C − B-v1 | lookup | 21 | +33.3 pts | [+14.3, +52.4] |
| C − B-v1 | analysis | 26 | +30.8 pts | [+15.4, +50.0] |

Judge hand-check: not yet filled (eval/handcheck.csv).

Page recall@5: share of questions whose gold evidence page (in the gold filing) is among the first 5 retrieved pages. Fast path: pages of the reranked chunks in rank order. Deep path: pages the tree agent cited as evidence, documents in shortlist order.
