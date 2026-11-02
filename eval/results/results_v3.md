# Results — v3 split

| System | n | Accuracy | Lookup | Analysis | Page recall@5 | Router acc. | Deep share | Cost/q | p50 s | p95 s |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 52 | 78.8% | 80.0% (n=15) | 78.4% (n=37) | 73.1% | – | – | $0.0027 | 14.3 | 19.0* |
| A-v1 | 52 | 34.6% | 33.3% (n=15) | 35.1% (n=37) | 34.6% | – | – | $0.0013 | 6.8 | 20.0 |
| A-v2 | 52 | 78.8% | 80.0% (n=15) | 78.4% (n=37) | 73.1% | – | – | $0.0027 | 9.0 | 19.6* |
| B | 52 | 94.2% | 93.3% (n=15) | 94.6% (n=37) | 92.3% | – | – | $0.0048 | 16.9 | 26.3* |
| B-v1 | 52 | 55.8% | 53.3% (n=15) | 56.8% (n=37) | 57.7% | – | – | $0.0056 | 18.9 | 32.3* |
| B-v2 | 52 | 80.8% | 80.0% (n=15) | 81.1% (n=37) | 78.8% | – | – | $0.0042 | 17.2 | 27.7* |
| C | 52 | 92.3% | 93.3% (n=15) | 91.9% (n=37) | 90.4% | 100.0% | 86.5% | $0.0053 | 27.5 | 33.0* |
| C-v1 | 52 | 55.8% | 66.7% (n=15) | 51.4% (n=37) | 55.8% | 100.0% | 88.5% | $0.0055 | 21.2 | 29.7* |
| C-v2 | 52 | 92.3% | 93.3% (n=15) | 91.9% (n=37) | 90.4% | 100.0% | 86.5% | $0.0051 | 10.0 | 21.2* |


\* latency includes cached LLM calls (use run_eval --no-cache for real latency).

## Paired bootstrap (95% CI, 10,000 resamples)

| Difference | Subset | n | Δ accuracy | 95% CI |
|---|---|---|---|---|
| B − A | all | 52 | +15.4 pts | [+5.8, +25.0] |
| B − A | lookup | 15 | +13.3 pts | [+0.0, +33.3] |
| B − A | analysis | 37 | +16.2 pts | [+5.4, +29.7] |
| C − A | all | 52 | +13.5 pts | [+5.8, +23.1] |
| C − A | lookup | 15 | +13.3 pts | [+0.0, +33.3] |
| C − A | analysis | 37 | +13.5 pts | [+2.7, +24.3] |
| C − B | all | 52 | -1.9 pts | [-5.8, +0.0] |
| C − B | lookup | 15 | +0.0 pts | [+0.0, +0.0] |
| C − B | analysis | 37 | -2.7 pts | [-8.1, +0.0] |
| A − A-v1 | all | 52 | +44.2 pts | [+30.8, +57.7] |
| A − A-v1 | lookup | 15 | +46.7 pts | [+20.0, +73.3] |
| A − A-v1 | analysis | 37 | +43.2 pts | [+27.0, +59.5] |
| B − B-v1 | all | 52 | +38.5 pts | [+25.0, +51.9] |
| B − B-v1 | lookup | 15 | +40.0 pts | [+13.3, +66.7] |
| B − B-v1 | analysis | 37 | +37.8 pts | [+21.6, +54.1] |
| C − C-v1 | all | 52 | +36.5 pts | [+23.1, +50.0] |
| C − C-v1 | lookup | 15 | +26.7 pts | [+6.7, +53.3] |
| C − C-v1 | analysis | 37 | +40.5 pts | [+24.3, +56.8] |
| C − B-v1 | all | 52 | +36.5 pts | [+23.1, +50.0] |
| C − B-v1 | lookup | 15 | +40.0 pts | [+13.3, +66.7] |
| C − B-v1 | analysis | 37 | +35.1 pts | [+21.6, +51.4] |
| A − A-v2 | all | 52 | +0.0 pts | [+0.0, +0.0] |
| A − A-v2 | lookup | 15 | +0.0 pts | [+0.0, +0.0] |
| A − A-v2 | analysis | 37 | +0.0 pts | [+0.0, +0.0] |
| B − B-v2 | all | 52 | +13.5 pts | [+5.8, +23.1] |
| B − B-v2 | lookup | 15 | +13.3 pts | [+0.0, +33.3] |
| B − B-v2 | analysis | 37 | +13.5 pts | [+2.7, +24.3] |
| C − C-v2 | all | 52 | +0.0 pts | [-5.8, +5.8] |
| C − C-v2 | lookup | 15 | +0.0 pts | [+0.0, +0.0] |
| C − C-v2 | analysis | 37 | +0.0 pts | [-8.1, +8.1] |
| C-v2 − C-v1 | all | 52 | +36.5 pts | [+23.1, +50.0] |
| C-v2 − C-v1 | lookup | 15 | +26.7 pts | [+6.7, +53.3] |
| C-v2 − C-v1 | analysis | 37 | +40.5 pts | [+24.3, +56.8] |

Judge hand-check: not yet filled (eval/handcheck.csv).

Page recall@5: share of questions whose gold evidence page (in the gold filing) is among the first 5 retrieved pages. Fast path: pages of the reranked chunks in rank order. Deep path: pages the tree agent cited as evidence, documents in shortlist order.
