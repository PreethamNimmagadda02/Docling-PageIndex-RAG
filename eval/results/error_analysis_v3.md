# Error analysis — v3 split

## Accuracy by question source

| System | FinanceBench | Hand-written |
|---|---|---|
| A | 78.8% (n=52) | nan% (n=0) |
| A-v1 | 34.6% (n=52) | nan% (n=0) |
| A-v2 | 78.8% (n=52) | nan% (n=0) |
| B | 94.2% (n=52) | nan% (n=0) |
| B-v1 | 55.8% (n=52) | nan% (n=0) |
| B-v2 | 80.8% (n=52) | nan% (n=0) |
| C | 92.3% (n=52) | nan% (n=0) |
| C-v1 | 55.8% (n=52) | nan% (n=0) |
| C-v2 | 92.3% (n=52) | nan% (n=0) |

Hand-written questions reuse the filings' wording, so they are easier for vector search; FinanceBench is the harder, more realistic set.

## A: 11 failures

| Category | Count |
|---|---|
| reasoning / answer (gold page retrieved) | 7 |
| retrieval miss (gold page not in reranked chunks) | 4 |

Examples:

- **financebench_id_00080** (analysis, PAYPAL_2022_10K, path fast) — *reasoning / answer (gold page retrieved)*. Q: Does Paypal have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that a — Gold: Yes. Paypal has a positive working capital of $ 1.6Bn as of FY2022 end. — Judge: The candidate gives working capital of $12,416M, not the gold's ~$1.6Bn, so the key figure differs even though both say it is positive.
- **financebench_id_00822** (analysis, FOOTLOCKER_2022_8K_dated-2022-05-20, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Were there any board member nominees who had substantially more votes against joining than the other nominees? — Gold: Yes, his name is Richard A. Johnson — Judge: The candidate says the evidence is missing and gives no answer, whereas the gold answer is yes, Richard A. Johnson had substantially more votes against (~16.1M vs. ~6.1M max for the others).
- **financebench_id_01936** (lookup, AMCOR_2023Q2_10Q, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: What is the nature & purpose of AMCOR's restructuring liability as oF Q2 of FY2023 close? — Gold: 87% of the total restructuring liability is related Employee liabilities. — Judge: The candidate says the evidence is missing and does not give the gold conclusion that about 87% of the restructuring liability is employee-related.
- **financebench_id_04103** (analysis, GENERALMILLS_2019_10K, path fast) — *reasoning / answer (gold page retrieved)*. Q: What is the FY2019 cash conversion cycle (CCC) for General Mills? CCC is defined as: DIO + DSO - DPO. DIO is defined as: 365 * (average inventory between FY2018 — Gold: -3.7 — Judge: The candidate says the evidence is insufficient and gives no CCC value, while the gold answer is -3.7.

## A-v1: 34 failures

| Category | Count |
|---|---|
| retrieval miss (gold page not in reranked chunks) | 28 |
| reasoning / answer (gold page retrieved) | 6 |

Examples:

- **financebench_id_00070** (analysis, AMERICANWATERWORKS_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Does American Water Works have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then pleas — Gold: No, American Water Works had negative working capital of -$1561M in FY 2022. — Judge: The candidate says the evidence is insufficient to determine working capital, while the gold answer is that working capital was negative (-$1561M).
- **financebench_id_00080** (analysis, PAYPAL_2022_10K, path fast) — *reasoning / answer (gold page retrieved)*. Q: Does Paypal have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that a — Gold: Yes. Paypal has a positive working capital of $ 1.6Bn as of FY2022 end. — Judge: The candidate gives working capital of $12.4B (and an adjusted $16.2B), while the gold answer is $1.6B; both say yes, but the key figure differs.
- **financebench_id_00206** (analysis, JPMORGAN_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Are JPM's gross margins historically consistent (not fluctuating more than roughly 2% each year)? If gross margins are not a relevant metric for a company like  — Gold: Since JPM is a financial institution, gross margin is not a relevant metric. — Judge: The candidate does say gross margin is a poor metric for JPMorgan, which matches the gold, but it frames this as the evidence not allowing an answer, and the grading instructions mark answers that say
- **financebench_id_01935** (lookup, AMCOR_2022_8K_dated-2022-07-01, path fast) — *reasoning / answer (gold page retrieved)*. Q: What was the key agenda of the AMCOR's 8k filing dated 1st July 2022? — Gold: Amcor Finance (USA), Inc. and Amcor Flexibles North America, Inc., entered into supplemental indentures relating to Guar — Judge: The candidate says the evidence does not state the filing's agenda and only infers it relates to supplemental indentures, without identifying the issuer substitution (novation) or the 2026 and 2028 no

## A-v2: 11 failures

| Category | Count |
|---|---|
| reasoning / answer (gold page retrieved) | 7 |
| retrieval miss (gold page not in reranked chunks) | 4 |

Examples:

- **financebench_id_00080** (analysis, PAYPAL_2022_10K, path fast) — *reasoning / answer (gold page retrieved)*. Q: Does Paypal have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that a — Gold: Yes. Paypal has a positive working capital of $ 1.6Bn as of FY2022 end. — Judge: Both answers say working capital is positive, but the candidate's headline figure of $12.4B differs from the gold $1.6B, and its adjusted figure of $16.2B also differs; the gold figure comes from a di
- **financebench_id_00822** (analysis, FOOTLOCKER_2022_8K_dated-2022-05-20, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Were there any board member nominees who had substantially more votes against joining than the other nominees? — Gold: Yes, his name is Richard A. Johnson — Judge: The candidate says the evidence is missing and names no nominee, while the gold answer is Yes, Richard A. Johnson.
- **financebench_id_01936** (lookup, AMCOR_2023Q2_10Q, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: What is the nature & purpose of AMCOR's restructuring liability as oF Q2 of FY2023 close? — Gold: 87% of the total restructuring liability is related Employee liabilities. — Judge: The candidate says the restructuring liability is not disclosed and cannot be determined, while the gold answer says 87% of it relates to employee liabilities.
- **financebench_id_04103** (analysis, GENERALMILLS_2019_10K, path fast) — *reasoning / answer (gold page retrieved)*. Q: What is the FY2019 cash conversion cycle (CCC) for General Mills? CCC is defined as: DIO + DSO - DPO. DIO is defined as: 365 * (average inventory between FY2018 — Gold: -3.7 — Judge: The candidate says the CCC cannot be computed because balance sheet data is missing and gives no numeric answer, while the gold answer is -3.7.

## B: 3 failures

| Category | Count |
|---|---|
| reasoning / answer (gold page in evidence) | 2 |
| wrong document (gold filing not shortlisted) | 1 |

Examples:

- **financebench_id_00080** (analysis, PAYPAL_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Does Paypal have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that a — Gold: Yes. Paypal has a positive working capital of $ 1.6Bn as of FY2022 end. — Judge: The candidate gives working capital of about $12.4B (or $16.2B adjusted), while the gold answer is $1.6B; the yes/no conclusion matches but the key figure differs.
- **financebench_id_00822** (analysis, FOOTLOCKER_2022_8K_dated-2022-05-20, path deep) — *wrong document (gold filing not shortlisted)*. Q: Were there any board member nominees who had substantially more votes against joining than the other nominees? — Gold: Yes, his name is Richard A. Johnson — Judge: The candidate says the evidence is missing and gives no answer, while the gold answer is yes, Richard A. Johnson had substantially more votes against.
- **financebench_id_05718** (lookup, AMERICANWATERWORKS_2020_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: How much (in USD billions) did American Water Works pay out in cash dividends for FY2020? Compute or extract the answer by primarily using the details outlined  — Gold: $0.40 — Judge: Candidate answers $0.39B ($389M) and explicitly rejects the $400M figure, which does not match the gold $0.40B.

## B-v1: 23 failures

| Category | Count |
|---|---|
| wrong document (gold filing not shortlisted) | 14 |
| wrong section (gold page never read) | 7 |
| reasoning / answer (gold page in evidence) | 2 |

Examples:

- **financebench_id_00080** (analysis, PAYPAL_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Does Paypal have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that a — Gold: Yes. Paypal has a positive working capital of $ 1.6Bn as of FY2022 end. — Judge: The candidate computes working capital of $12,416 million, while the gold answer is about $1.6 billion, so the key figure differs even though both say yes, positive.
- **financebench_id_00206** (analysis, JPMORGAN_2022_10K, path deep) — *wrong document (gold filing not shortlisted)*. Q: Are JPM's gross margins historically consistent (not fluctuating more than roughly 2% each year)? If gross margins are not a relevant metric for a company like  — Gold: Since JPM is a financial institution, gross margin is not a relevant metric. — Judge: The candidate says the evidence is insufficient and does not state that gross margin is not a relevant metric for JPM as a financial institution, so it misses the gold conclusion.
- **financebench_id_00552** (analysis, MICROSOFT_2023_10K, path deep) — *wrong document (gold filing not shortlisted)*. Q: Has Microsoft increased its debt on balance sheet between FY2023 and the FY2022 period? — Gold: No. Microsoft decreased its debt by $2.5bn in FY 2023 vs FY 2022. — Judge: The candidate gives no answer, saying the evidence is missing, so it does not reach the gold conclusion that Microsoft's debt decreased by about $2.5bn.
- **financebench_id_00839** (analysis, FOOTLOCKER_2022_8K_dated_2022-08-19, path deep) — *wrong section (gold page never read)*. Q: Does Foot Locker's new CEO have previous CEO experience in a similar company to Footlocker? — Gold: Yes. She was previous CEO of Ulta Beauty which means she had to manage a large retail company that has brick and mortar  — Judge: The candidate opens with "Yes, in part" and says the evidence only partly supports Ulta being a similar company, so it hedges instead of giving the gold answer's clear yes.
- **financebench_id_01482** (lookup, PEPSICO_2023_8K_dated-2023-05-05, path deep) — *wrong section (gold page never read)*. Q: At the Pepsico AGM held on May 3, 2023, what was the outcome of the shareholder vote on the shareholder proposal for a congruency report by Pepsico on net-zero  — Gold: The shareholder proposal for a congruency report by Pepsico on net-zero emissions policies was defeated. — Judge: The candidate says the evidence is missing and gives no outcome, so it does not reach the gold conclusion that the proposal was defeated.

## B-v2: 10 failures

| Category | Count |
|---|---|
| wrong section (gold page never read) | 7 |
| wrong document (gold filing not shortlisted) | 2 |
| reasoning / answer (gold page in evidence) | 1 |

Examples:

- **financebench_id_00080** (analysis, PAYPAL_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Does Paypal have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that a — Gold: Yes. Paypal has a positive working capital of $ 1.6Bn as of FY2022 end. — Judge: The candidate reports working capital of about $12.4 billion, while the gold answer is $1.6 billion, so the key figure differs even though both say the answer is yes.
- **financebench_id_00206** (analysis, JPMORGAN_2022_10K, path deep) — *wrong document (gold filing not shortlisted)*. Q: Are JPM's gross margins historically consistent (not fluctuating more than roughly 2% each year)? If gross margins are not a relevant metric for a company like  — Gold: Since JPM is a financial institution, gross margin is not a relevant metric. — Judge: The candidate hedges and says the evidence cannot answer the question, only suggesting from general knowledge that gross margin would likely not apply to JPM, instead of stating definitively that gros
- **financebench_id_00822** (analysis, FOOTLOCKER_2022_8K_dated-2022-05-20, path deep) — *wrong document (gold filing not shortlisted)*. Q: Were there any board member nominees who had substantially more votes against joining than the other nominees? — Gold: Yes, his name is Richard A. Johnson — Judge: The candidate says the evidence is missing and does not identify Richard A. Johnson, so it does not reach the gold answer's conclusion.
- **financebench_id_04080** (analysis, NIKE_2021_10K, path deep) — *wrong section (gold page never read)*. Q: When primarily referencing the income statement and the statement of financial position, what is the FY2021 inventory turnover ratio for Nike? Inventory turnove — Gold: 3.46 — Judge: The candidate gave no numeric answer and said it could not compute the ratio because evidence was missing, so it does not match the gold answer of 3.46.
- **financebench_id_04412** (analysis, LOCKHEEDMARTIN_2020_10K, path deep) — *wrong section (gold page never read)*. Q: We need to calculate a reasonable approximation (or exact number if possible) of a financial metric. Basing your judgment by information plainly provided in the — Gold: 1.33 — Judge: The candidate gave no numeric answer and said the evidence was missing, so it does not reach the gold answer of 1.33.

## C: 4 failures

| Category | Count |
|---|---|
| reasoning / answer (gold page in evidence) | 3 |
| wrong document (gold filing not shortlisted) | 1 |

Examples:

- **financebench_id_00080** (analysis, PAYPAL_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Does Paypal have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that a — Gold: Yes. Paypal has a positive working capital of $ 1.6Bn as of FY2022 end. — Judge: The candidate says working capital is about $12.4B (or $16.2B excluding customer balances), while the gold answer is about $1.6B; the yes/no conclusion matches, but the key figure differs substantiall
- **financebench_id_00822** (analysis, FOOTLOCKER_2022_8K_dated-2022-05-20, path deep) — *wrong document (gold filing not shortlisted)*. Q: Were there any board member nominees who had substantially more votes against joining than the other nominees? — Gold: Yes, his name is Richard A. Johnson — Judge: The candidate says the evidence is missing and gives no answer, while the gold answer is yes, Richard A. Johnson, with about 16.1M votes against.
- **financebench_id_05718** (lookup, AMERICANWATERWORKS_2020_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: How much (in USD billions) did American Water Works pay out in cash dividends for FY2020? Compute or extract the answer by primarily using the details outlined  — Gold: $0.40 — Judge: Candidate answers $0.39B ($389M) and explicitly rejects the $400M figure, which does not match the gold $0.40B.

## C-v1: 23 failures

| Category | Count |
|---|---|
| wrong document (gold filing not shortlisted) | 14 |
| wrong section (gold page never read) | 6 |
| reasoning / answer (gold page in evidence) | 1 |
| reasoning / answer (gold page retrieved) | 1 |
| retrieval miss (gold page not in reranked chunks) | 1 |

Examples:

- **financebench_id_00080** (analysis, PAYPAL_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Does Paypal have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that a — Gold: Yes. Paypal has a positive working capital of $ 1.6Bn as of FY2022 end. — Judge: The candidate's headline working capital is $12.4B (total current assets minus total current liabilities), but the gold answer is $1.6B, so the key figure differs, and its alternative $16.2B figure al
- **financebench_id_00206** (analysis, JPMORGAN_2022_10K, path deep) — *wrong document (gold filing not shortlisted)*. Q: Are JPM's gross margins historically consistent (not fluctuating more than roughly 2% each year)? If gross margins are not a relevant metric for a company like  — Gold: Since JPM is a financial institution, gross margin is not a relevant metric. — Judge: The candidate says the evidence is missing and never concludes that gross margin is not a relevant metric for a financial institution like JPM, which is the gold answer's conclusion.
- **financebench_id_00552** (analysis, MICROSOFT_2023_10K, path deep) — *wrong document (gold filing not shortlisted)*. Q: Has Microsoft increased its debt on balance sheet between FY2023 and the FY2022 period? — Gold: No. Microsoft decreased its debt by $2.5bn in FY 2023 vs FY 2022. — Judge: The candidate says the evidence is missing and gives no conclusion, while the gold answer is that Microsoft's debt decreased by about $2.5bn from FY2022 to FY2023.
- **financebench_id_00839** (analysis, FOOTLOCKER_2022_8K_dated_2022-08-19, path deep) — *wrong section (gold page never read)*. Q: Does Foot Locker's new CEO have previous CEO experience in a similar company to Footlocker? — Gold: Yes. She was previous CEO of Ulta Beauty which means she had to manage a large retail company that has brick and mortar  — Judge: The candidate hedges with "Yes, in part" and says the evidence cannot confirm Ulta Beauty is similar to Foot Locker, whereas the gold answer says plainly yes, she was CEO of a similar large retailer.
- **financebench_id_01163** (analysis, NIKE_2023_10K, path deep) — *wrong section (gold page never read)*. Q: Among operations, investing, and financing activities, which brought in the most (or lost the least) cash flow for Nike in FY2023? — Gold: Among the three, cash flow from operations was the highest for Nike in FY2023. — Judge: The candidate says the evidence lacks financing data and that the three-way comparison cannot be completed, so it does not commit to operations as the highest of the three, which the grading rules tre

## C-v2: 4 failures

| Category | Count |
|---|---|
| reasoning / answer (gold page in evidence) | 3 |
| wrong document (gold filing not shortlisted) | 1 |

Examples:

- **financebench_id_00080** (analysis, PAYPAL_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Does Paypal have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that a — Gold: Yes. Paypal has a positive working capital of $ 1.6Bn as of FY2022 end. — Judge: The candidate's headline working capital is $12.4B, not the gold $1.6B, and its adjusted figure of $16.2B also differs; only the 'positive' conclusion matches.
- **financebench_id_00822** (analysis, FOOTLOCKER_2022_8K_dated-2022-05-20, path deep) — *wrong document (gold filing not shortlisted)*. Q: Were there any board member nominees who had substantially more votes against joining than the other nominees? — Gold: Yes, his name is Richard A. Johnson — Judge: The candidate says the evidence is missing and gives no answer, while the gold answer is Yes, Richard A. Johnson, with about 16.1 million votes against.
- **financebench_id_04103** (analysis, GENERALMILLS_2019_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: What is the FY2019 cash conversion cycle (CCC) for General Mills? CCC is defined as: DIO + DSO - DPO. DIO is defined as: 365 * (average inventory between FY2018 — Gold: -3.7 — Judge: The candidate says the CCC cannot be computed because balance sheet data is missing and gives no numeric answer, while the gold answer is -3.7.
