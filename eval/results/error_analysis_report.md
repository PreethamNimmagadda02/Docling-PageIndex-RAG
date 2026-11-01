# Error analysis — report split

## Accuracy by question source

| System | FinanceBench | Hand-written |
|---|---|---|
| A | 48.6% (n=37) | 90.0% (n=10) |
| A-norerank | 48.6% (n=37) | 80.0% (n=10) |
| A-norerank-v1 | 27.0% (n=37) | 60.0% (n=10) |
| A-v1 | 27.0% (n=37) | 80.0% (n=10) |
| B | 67.6% (n=37) | 90.0% (n=10) |
| B-v1 | 43.2% (n=37) | 90.0% (n=10) |
| C | 81.1% (n=37) | 100.0% (n=10) |
| C-v1 | 40.5% (n=37) | 100.0% (n=10) |

Hand-written questions reuse the filings' wording, so they are easier for vector search; FinanceBench is the harder, more realistic set.

## A: 20 failures

| Category | Count |
|---|---|
| retrieval miss (gold page not in reranked chunks) | 15 |
| reasoning / answer (gold page retrieved) | 5 |

Examples:

- **financebench_id_00215** (analysis, VERIZON_2022_10K, path fast) — *reasoning / answer (gold page retrieved)*. Q: Is Verizon a capital intensive business based on FY 2022 data? — Gold: Yes. Verizon's capital intensity ratio was approximately 2.774729. This means that it took approximately $2.77 of assets — Judge: The candidate says Yes, but it never gives the gold capital intensity ratio (total assets / revenue ≈ 2.77) and states that consolidated revenue is missing from the evidence, which the grading rules t
- **financebench_id_00216** (analysis, VERIZON_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Does Verizon have a reasonably healthy liquidity profile based on its quick ratio for FY 2022? If the quick ratio is not relevant to measure liquidity, please s — Gold: No. The quick ratio was approximately 0.54 for Verizon. It indicated that Verizon does not have a healthy liquidity prof — Judge: The candidate says the evidence is missing and gives no quick ratio, so it neither reaches the gold figure of about 0.54 nor the conclusion that Verizon's liquidity is not healthy.
- **financebench_id_00222** (analysis, AMD_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Does AMD have a reasonably healthy liquidity profile based on its quick ratio for FY22? If the quick ratio is not relevant to measure liquidity, please state th — Gold: Yes. The quick ratio is 1.57, calculated as (cash and cash equivalents+Short term investments+Accounts receivable, net+r — Judge: The candidate says the evidence lacks the inputs and gives no conclusion, while the gold answer is Yes with a quick ratio of 1.57.
- **financebench_id_00540** (analysis, AES_2022_10K, path fast) — *reasoning / answer (gold page retrieved)*. Q: Roughly how many times has AES Corporation sold its inventory in FY2022? Calculate inventory turnover ratio for the FY2022; if conventional inventory management — Gold: AES has converted inventory 9.5 times in FY 2022. — Judge: The candidate's headline answer is about 12x using average inventory, which differs from the gold 9.5x (ending inventory). It mentions 9.54x only as an alternative and hedges between the two figures.

## A-norerank: 21 failures

| Category | Count |
|---|---|
| retrieval miss (gold page not in reranked chunks) | 12 |
| reasoning / answer (gold page retrieved) | 9 |

Examples:

- **financebench_id_00215** (analysis, VERIZON_2022_10K, path fast) — *reasoning / answer (gold page retrieved)*. Q: Is Verizon a capital intensive business based on FY 2022 data? — Gold: Yes. Verizon's capital intensity ratio was approximately 2.774729. This means that it took approximately $2.77 of assets — Judge: The candidate says 'Yes' but uses capex/revenue (~17%) instead of the gold's total assets/revenue ratio of ~2.77, and says total assets are unavailable, so the key figure does not match.
- **financebench_id_00216** (analysis, VERIZON_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Does Verizon have a reasonably healthy liquidity profile based on its quick ratio for FY 2022? If the quick ratio is not relevant to measure liquidity, please s — Gold: No. The quick ratio was approximately 0.54 for Verizon. It indicated that Verizon does not have a healthy liquidity prof — Judge: The candidate says the evidence is insufficient to compute the quick ratio and gives no figure or yes/no conclusion, whereas the gold answer is No, with a quick ratio of about 0.54.
- **financebench_id_00222** (analysis, AMD_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Does AMD have a reasonably healthy liquidity profile based on its quick ratio for FY22? If the quick ratio is not relevant to measure liquidity, please state th — Gold: Yes. The quick ratio is 1.57, calculated as (cash and cash equivalents+Short term investments+Accounts receivable, net+r — Judge: The candidate says the evidence lacks the balance sheet inputs and gives no quick ratio or yes/no conclusion, whereas the gold answer is yes with a quick ratio of 1.57.
- **financebench_id_00540** (analysis, AES_2022_10K, path fast) — *reasoning / answer (gold page retrieved)*. Q: Roughly how many times has AES Corporation sold its inventory in FY2022? Calculate inventory turnover ratio for the FY2022; if conventional inventory management — Gold: AES has converted inventory 9.5 times in FY 2022. — Judge: The candidate says the evidence lacks the needed inputs and gives no turnover figure, whereas the gold answer is about 9.5 times (10069/1055).

## A-norerank-v1: 31 failures

| Category | Count |
|---|---|
| retrieval miss (gold page not in reranked chunks) | 20 |
| reasoning / answer (gold page retrieved) | 11 |

Examples:

- **financebench_id_00215** (analysis, VERIZON_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Is Verizon a capital intensive business based on FY 2022 data? — Gold: Yes. Verizon's capital intensity ratio was approximately 2.774729. This means that it took approximately $2.77 of assets — Judge: The candidate concludes Verizon is capital intensive, which matches the gold yes, but it never gives the capital intensity ratio of about 2.77 (assets/revenue) and says revenue and total asset data ar
- **financebench_id_00216** (analysis, VERIZON_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Does Verizon have a reasonably healthy liquidity profile based on its quick ratio for FY 2022? If the quick ratio is not relevant to measure liquidity, please s — Gold: No. The quick ratio was approximately 0.54 for Verizon. It indicated that Verizon does not have a healthy liquidity prof — Judge: The candidate says the evidence is missing and gives no quick ratio, whereas the gold answer is about 0.54 and concludes Verizon's liquidity is not healthy.
- **financebench_id_00540** (analysis, AES_2022_10K, path fast) — *reasoning / answer (gold page retrieved)*. Q: Roughly how many times has AES Corporation sold its inventory in FY2022? Calculate inventory turnover ratio for the FY2022; if conventional inventory management — Gold: AES has converted inventory 9.5 times in FY 2022. — Judge: The candidate says the evidence is missing and gives no turnover ratio, while the gold answer is about 9.5 times (cost of sales 10069 / inventory 1055).
- **financebench_id_00605** (analysis, ULTABEAUTY_2023Q4_EARNINGS, path fast) — *reasoning / answer (gold page retrieved)*. Q: What percent of Ulta Beauty's total spend on stock repurchases for FY 2023 occurred in Q4 of FY2023? — Gold: 36%. The answer here assumes FY2023 refers to the 12 months ended on January 28, 2023 (although the company refers to th — Judge: The candidate says the evidence does not directly answer the question and treats fiscal 2022 only as a proxy, which hedges and doesn't commit to the gold interpretation; it also gives about 36.5% inst

## A-v1: 29 failures

| Category | Count |
|---|---|
| retrieval miss (gold page not in reranked chunks) | 23 |
| reasoning / answer (gold page retrieved) | 6 |

Examples:

- **financebench_id_00215** (analysis, VERIZON_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Is Verizon a capital intensive business based on FY 2022 data? — Gold: Yes. Verizon's capital intensity ratio was approximately 2.774729. This means that it took approximately $2.77 of assets — Judge: The candidate says yes, matching the gold conclusion, but it never gives the gold capital intensity ratio (about 2.77, total assets / revenue). It also states that revenue is missing from the evidence
- **financebench_id_00216** (analysis, VERIZON_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Does Verizon have a reasonably healthy liquidity profile based on its quick ratio for FY 2022? If the quick ratio is not relevant to measure liquidity, please s — Gold: No. The quick ratio was approximately 0.54 for Verizon. It indicated that Verizon does not have a healthy liquidity prof — Judge: The candidate says the quick ratio cannot be calculated because the evidence is missing, and it gives no ratio or yes/no conclusion, whereas the gold answer is a quick ratio of about 0.54 and 'No' on 
- **financebench_id_00540** (analysis, AES_2022_10K, path fast) — *reasoning / answer (gold page retrieved)*. Q: Roughly how many times has AES Corporation sold its inventory in FY2022? Calculate inventory turnover ratio for the FY2022; if conventional inventory management — Gold: AES has converted inventory 9.5 times in FY 2022. — Judge: The candidate did not compute the ratio (gold: about 9.5x, from 10,069/1,055) and said the inventory figure was missing from the evidence.
- **financebench_id_00605** (analysis, ULTABEAUTY_2023Q4_EARNINGS, path fast) — *reasoning / answer (gold page retrieved)*. Q: What percent of Ulta Beauty's total spend on stock repurchases for FY 2023 occurred in Q4 of FY2023? — Gold: 36%. The answer here assumes FY2023 refers to the 12 months ended on January 28, 2023 (although the company refers to th — Judge: The candidate computes about 36.5% (matching the gold 36% in substance) for the year ended Jan 28, 2023, but it says the question as worded is not directly answered and that the FY2023 data it would n

## B: 13 failures

| Category | Count |
|---|---|
| reasoning / answer (gold page in evidence) | 10 |
| wrong section (gold page never read) | 3 |

Examples:

- **financebench_id_00215** (analysis, VERIZON_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Is Verizon a capital intensive business based on FY 2022 data? — Gold: Yes. Verizon's capital intensity ratio was approximately 2.774729. This means that it took approximately $2.77 of assets — Judge: The candidate says yes, but it uses capex/revenue (16.9%) instead of the gold total assets/revenue ratio of about 2.77, and it states that the balance sheet data was unavailable, so it never gives the
- **financebench_id_00216** (analysis, VERIZON_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Does Verizon have a reasonably healthy liquidity profile based on its quick ratio for FY 2022? If the quick ratio is not relevant to measure liquidity, please s — Gold: No. The quick ratio was approximately 0.54 for Verizon. It indicated that Verizon does not have a healthy liquidity prof — Judge: The candidate's headline quick ratio is 0.71, which differs from the gold 0.54; it saw the 0.54 figure and rejected it. Both answers conclude the liquidity profile is not healthy, but the key figure d
- **financebench_id_01328** (lookup, PEPSICO_2022_10K, path deep) — *wrong section (gold page never read)*. Q: What is the quantity of restructuring costs directly outlined in Pepsico's income statements for FY2022? If restructuring costs are not explicitly outlined then — Gold: Pepsico's restructuring costs in FY2022 amounted to $411 million . — Judge: The candidate answered 0, stating no restructuring line appears in the income statement, but the gold answer is $411 million, so the key figure differs.
- **financebench_id_02419** (lookup, Pfizer_2023Q2_10Q, path deep) — *wrong section (gold page never read)*. Q: As of Q2'2023, is Pfizer spinning off any large business segments? — Gold: Yes, it's spinning off Upjohn. — Judge: The candidate answers 'No' with no planned spin-off, while the gold answer is 'Yes, it's spinning off Upjohn', so the yes/no conclusion differs.

## B-v1: 22 failures

| Category | Count |
|---|---|
| reasoning / answer (gold page in evidence) | 9 |
| wrong document (gold filing not shortlisted) | 7 |
| wrong section (gold page never read) | 3 |
| read the gold page but did not cite it | 3 |

Examples:

- **financebench_id_00215** (analysis, VERIZON_2022_10K, path deep) — *wrong section (gold page never read)*. Q: Is Verizon a capital intensive business based on FY 2022 data? — Gold: Yes. Verizon's capital intensity ratio was approximately 2.774729. This means that it took approximately $2.77 of assets — Judge: The candidate does not conclude that Verizon is capital intensive, says the evidence is insufficient, and never gives the gold capital intensity ratio of about 2.77 (total assets / revenue).
- **financebench_id_00216** (analysis, VERIZON_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Does Verizon have a reasonably healthy liquidity profile based on its quick ratio for FY 2022? If the quick ratio is not relevant to measure liquidity, please s — Gold: No. The quick ratio was approximately 0.54 for Verizon. It indicated that Verizon does not have a healthy liquidity prof — Judge: The candidate's 0.54 ratio matches the gold figure, but it hedges on the yes/no question, saying the ratio 'cannot be judged definitively healthy or unhealthy' and that management's statement points t
- **financebench_id_00222** (analysis, AMD_2022_10K, path deep) — *wrong document (gold filing not shortlisted)*. Q: Does AMD have a reasonably healthy liquidity profile based on its quick ratio for FY22? If the quick ratio is not relevant to measure liquidity, please state th — Gold: Yes. The quick ratio is 1.57, calculated as (cash and cash equivalents+Short term investments+Accounts receivable, net+r — Judge: The candidate says the evidence is missing and gives no conclusion, while the gold answer says yes with a quick ratio of 1.57.
- **financebench_id_00540** (analysis, AES_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Roughly how many times has AES Corporation sold its inventory in FY2022? Calculate inventory turnover ratio for the FY2022; if conventional inventory management — Gold: AES has converted inventory 9.5 times in FY 2022. — Judge: The candidate headlines about 12 times (average-balance) and gives 9.5x only as a comparison, so it hedges between answers and its primary figure differs from the gold 9.5x.
- **financebench_id_00601** (lookup, ULTABEAUTY_2023Q4_EARNINGS, path deep) — *wrong document (gold filing not shortlisted)*. Q: What drove the reduction in SG&A expense as a percent of net sales in FY2023? — Gold: Lower marketing expenses and leverage of incentive compensation due to higher sales. The answer here assumes FY2023 refe — Judge: The candidate says the evidence does not explain the drivers and never gives the gold answer's main point (lower marketing expenses and leverage of incentive compensation on higher sales); it also ana

## C: 7 failures

| Category | Count |
|---|---|
| reasoning / answer (gold page in evidence) | 7 |

Examples:

- **financebench_id_00215** (analysis, VERIZON_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Is Verizon a capital intensive business based on FY 2022 data? — Gold: Yes. Verizon's capital intensity ratio was approximately 2.774729. This means that it took approximately $2.77 of assets — Judge: The candidate concludes 'Yes' but never gives the gold capital intensity ratio (total assets / revenue ≈ 2.77); it uses capex/revenue (16.9%) and PP&E/assets (28.3%) instead, so the key figure differs
- **financebench_id_00216** (analysis, VERIZON_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Does Verizon have a reasonably healthy liquidity profile based on its quick ratio for FY 2022? If the quick ratio is not relevant to measure liquidity, please s — Gold: No. The quick ratio was approximately 0.54 for Verizon. It indicated that Verizon does not have a healthy liquidity prof — Judge: The candidate's headline quick ratio is 0.71, which does not match the gold figure of about 0.54. It reached 0.71 by excluding only inventories and not prepaid expenses, and it dismissed the 0.54 figu

## C-v1: 22 failures

| Category | Count |
|---|---|
| reasoning / answer (gold page in evidence) | 7 |
| wrong document (gold filing not shortlisted) | 7 |
| wrong section (gold page never read) | 3 |
| read the gold page but did not cite it | 2 |
| retrieval miss (gold page not in reranked chunks) | 2 |
| reasoning / answer (gold page retrieved) | 1 |

Examples:

- **financebench_id_00215** (analysis, VERIZON_2022_10K, path deep) — *wrong section (gold page never read)*. Q: Is Verizon a capital intensive business based on FY 2022 data? — Gold: Yes. Verizon's capital intensity ratio was approximately 2.774729. This means that it took approximately $2.77 of assets — Judge: The candidate says the evidence is missing and cannot confirm capital intensity, and it never gives the gold capital intensity ratio of about 2.77 (assets/revenue) or a clear 'Yes'.
- **financebench_id_00216** (analysis, VERIZON_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Does Verizon have a reasonably healthy liquidity profile based on its quick ratio for FY 2022? If the quick ratio is not relevant to measure liquidity, please s — Gold: No. The quick ratio was approximately 0.54 for Verizon. It indicated that Verizon does not have a healthy liquidity prof — Judge: The quick ratio of ~0.54 matches the gold figure, but the answer hedges on the yes/no, saying the evidence lacks a benchmark and that management statements support a more favorable view, rather than c
- **financebench_id_00222** (analysis, AMD_2022_10K, path deep) — *wrong document (gold filing not shortlisted)*. Q: Does AMD have a reasonably healthy liquidity profile based on its quick ratio for FY22? If the quick ratio is not relevant to measure liquidity, please state th — Gold: Yes. The quick ratio is 1.57, calculated as (cash and cash equivalents+Short term investments+Accounts receivable, net+r — Judge: The candidate says the evidence is missing and gives no quick ratio or yes/no conclusion, whereas the gold answer says yes with a quick ratio of 1.57.
- **financebench_id_00517** (analysis, BOEING_2022_10K, path deep) — *wrong section (gold page never read)*. Q: Are there any product categories / service categories that represent more than 20% of Boeing's revenue for FY2022? — Gold: Yes. Boeing has product and service categories that represent more than 20% of Boeing's revenue for FY2022. These catego — Judge: The gold answer lists three categories above 20% (Commercial Airplanes 39%, Defense 35%, Services 26%), but the candidate names only two and says Global Services revenue cannot be assessed, so it miss
- **financebench_id_00540** (analysis, AES_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Roughly how many times has AES Corporation sold its inventory in FY2022? Calculate inventory turnover ratio for the FY2022; if conventional inventory management — Gold: AES has converted inventory 9.5 times in FY 2022. — Judge: The candidate computes 9.5x on a year-end basis, matching the gold answer, but headlines a hedged range of 10 to 12 times and also offers a 12.1x average-based figure, so it does not commit to the gol
