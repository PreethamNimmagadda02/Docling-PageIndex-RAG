# Error analysis — fresh split

## Accuracy by question source

| System | FinanceBench | Hand-written |
|---|---|---|
| A | 62.5% (n=24) | nan% (n=0) |
| A-v1 | 50.0% (n=24) | nan% (n=0) |
| B | 75.0% (n=24) | nan% (n=0) |
| B-v1 | 79.2% (n=24) | nan% (n=0) |
| C | 83.3% (n=24) | nan% (n=0) |
| C-v1 | 70.8% (n=24) | nan% (n=0) |

Hand-written questions reuse the filings' wording, so they are easier for vector search; FinanceBench is the harder, more realistic set.

## A: 9 failures

| Category | Count |
|---|---|
| retrieval miss (gold page not in reranked chunks) | 5 |
| reasoning / answer (gold page retrieved) | 4 |

Examples:

- **financebench_id_00005** (analysis, CORNING_2022_10K, path fast) — *reasoning / answer (gold page retrieved)*. Q: Does Corning have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that  — Gold: Yes. Corning had a positive working capital amount of $831 million by FY 2022 close. This answer considers only operatin — Judge: The candidate gives working capital of $2,278 million (total current assets minus total current liabilities), while the gold answer is $831 million using only operating current items; the yes/no concl
- **financebench_id_00438** (analysis, ADOBE_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Does Adobe have an improving operating margin profile as of FY2022? If operating margin is not a useful metric for a company like this, then state that and expl — Gold: No the operating margins of Adobe have recently declined from 36.8% in FY 2021 to 34.6% in FY2022. A drop by 2.2% in a y — Judge: The candidate says the evidence lacks operating income data and does not determine whether operating margin improved, so it never gives the gold conclusion that margin declined from 36.8% to 34.6%; it
- **financebench_id_00521** (lookup, ULTABEAUTY_2023_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: What are major acquisitions that Ulta Beauty has done in FY2023 and FY2022? — Gold: Ulta Beauty did not make any acquisitions in FY2023 and FY2022. — Judge: The candidate says the evidence does not identify any acquisitions and that the cash flow statement is missing, so it hedges instead of stating the gold conclusion that Ulta made no acquisitions in th
- **financebench_id_00651** (analysis, JOHNSON_JOHNSON_2022Q4_EARNINGS, path fast) — *reasoning / answer (gold page retrieved)*. Q: Is growth in JnJ's adjusted EPS expected to accelerate in FY2023? — Gold: No, rate of growth in adjusted EPS is expected to decelerate slightly from 3.6% in FY2022 to 3.5% in FY2023. — Judge: The candidate's headline answer is 'Yes', with growth accelerating from 3.6% to 4.0%, which contradicts the gold answer of 'No' (deceleration to 3.5%). It mentions 3.5% only as a caveat on the operati

## A-v1: 12 failures

| Category | Count |
|---|---|
| retrieval miss (gold page not in reranked chunks) | 10 |
| reasoning / answer (gold page retrieved) | 2 |

Examples:

- **financebench_id_00005** (analysis, CORNING_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Does Corning have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that  — Gold: Yes. Corning had a positive working capital amount of $831 million by FY 2022 close. This answer considers only operatin — Judge: The candidate says the evidence is insufficient and gives no yes/no or figure, while the gold answer is yes, with positive working capital of $831 million.
- **financebench_id_00299** (analysis, JPMORGAN_2021Q1_10Q, path fast) — *reasoning / answer (gold page retrieved)*. Q: Which of JPM's business segments had the lowest net revenue in 2021 Q1? — Gold: Corporate. Its net revenue was -$473 million. — Judge: The candidate's headline answer is Commercial Banking at $2,393 million, and it only conditionally mentions Corporate at $(473) million, so it hedges between answers instead of committing to the gold 
- **financebench_id_00438** (analysis, ADOBE_2022_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: Does Adobe have an improving operating margin profile as of FY2022? If operating margin is not a useful metric for a company like this, then state that and expl — Gold: No the operating margins of Adobe have recently declined from 36.8% in FY 2021 to 34.6% in FY2022. A drop by 2.2% in a y — Judge: The candidate says the evidence is missing and does not reach the gold conclusion that operating margin declined from 36.8% to 34.6%, so it gives no yes/no answer.
- **financebench_id_00651** (analysis, JOHNSON_JOHNSON_2022Q4_EARNINGS, path fast) — *reasoning / answer (gold page retrieved)*. Q: Is growth in JnJ's adjusted EPS expected to accelerate in FY2023? — Gold: No, rate of growth in adjusted EPS is expected to decelerate slightly from 3.6% in FY2022 to 3.5% in FY2023. — Judge: The candidate answers 'Yes' (growth accelerating, 4% to 12.5%) while the gold answer is 'No' (3.6% in FY2022 to 3.5% in FY2023, a slight deceleration). It also hedges and says the evidence is missing.

## B: 6 failures

| Category | Count |
|---|---|
| wrong section (gold page never read) | 5 |
| read the gold page but did not cite it | 1 |

Examples:

- **financebench_id_00005** (analysis, CORNING_2022_10K, path deep) — *wrong section (gold page never read)*. Q: Does Corning have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that  — Gold: Yes. Corning had a positive working capital amount of $831 million by FY 2022 close. This answer considers only operatin — Judge: Both answers say working capital is positive, but the candidate's key figure of $2,278 million differs from the gold answer's $831 million, which is a different calculation basis.
- **financebench_id_00299** (analysis, JPMORGAN_2021Q1_10Q, path deep) — *wrong section (gold page never read)*. Q: Which of JPM's business segments had the lowest net revenue in 2021 Q1? — Gold: Corporate. Its net revenue was -$473 million. — Judge: The candidate's primary answer is Commercial Banking ($2,393M), not Corporate (-$473M), and its conditional mention of Corporate is a hedge rather than a commitment to the gold conclusion.
- **financebench_id_02987** (analysis, ACTIVISIONBLIZZARD_2019_10K, path deep) — *read the gold page but did not cite it*. Q: What is the FY2019 fixed asset turnover ratio for Activision Blizzard? Fixed asset turnover ratio is defined as: FY2019 revenue / (average PP&E between FY2018 a — Gold: 24.26 — Judge: The candidate did not provide the ratio (gold 24.26) and said FY2019 revenue was missing, so it reached no final answer.

## B-v1: 5 failures

| Category | Count |
|---|---|
| wrong section (gold page never read) | 4 |
| wrong document (gold filing not shortlisted) | 1 |

Examples:

- **financebench_id_00005** (analysis, CORNING_2022_10K, path deep) — *wrong section (gold page never read)*. Q: Does Corning have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that  — Gold: Yes. Corning had a positive working capital amount of $831 million by FY 2022 close. This answer considers only operatin — Judge: Both answers say working capital is positive, but the candidate's figure of $2,278 million differs from the gold figure of $831 million, and the two use different calculation bases.
- **financebench_id_00521** (lookup, ULTABEAUTY_2023_10K, path deep) — *wrong section (gold page never read)*. Q: What are major acquisitions that Ulta Beauty has done in FY2023 and FY2022? — Gold: Ulta Beauty did not make any acquisitions in FY2023 and FY2022. — Judge: The candidate says the evidence does not identify any acquisitions but hedges that the filings 'don't fully rule acquisitions out' and that the evidence is missing, rather than stating plainly that th
- **financebench_id_08135** (analysis, AMAZON_2017_10K, path deep) — *wrong document (gold filing not shortlisted)*. Q: What is Amazon's year-over-year change in revenue from FY2016 to FY2017 (in units of percents and round to one decimal place)? Calculate what was asked by utili — Gold: 30.8% — Judge: The candidate says the evidence is missing and gives no figure, so it does not reach the gold answer of 30.8%.

## C: 4 failures

| Category | Count |
|---|---|
| reasoning / answer (gold page in evidence) | 2 |
| reasoning / answer (gold page retrieved) | 1 |
| wrong section (gold page never read) | 1 |

Examples:

- **financebench_id_00005** (analysis, CORNING_2022_10K, path deep) — *reasoning / answer (gold page in evidence)*. Q: Does Corning have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that  — Gold: Yes. Corning had a positive working capital amount of $831 million by FY 2022 close. This answer considers only operatin — Judge: The candidate gives working capital of $2,278M (total current assets less total current liabilities), while the gold answer is $831M (operating items only); both say positive, but the key figure diffe
- **financebench_id_00299** (analysis, JPMORGAN_2021Q1_10Q, path deep) — *reasoning / answer (gold page in evidence)*. Q: Which of JPM's business segments had the lowest net revenue in 2021 Q1? — Gold: Corporate. Its net revenue was -$473 million. — Judge: The candidate's main answer is Commercial Banking ($2,393M), but the gold answer is Corporate (-$473M); the candidate mentions Corporate only as a caveat and hedges between the two.
- **financebench_id_00651** (analysis, JOHNSON_JOHNSON_2022Q4_EARNINGS, path fast) — *reasoning / answer (gold page retrieved)*. Q: Is growth in JnJ's adjusted EPS expected to accelerate in FY2023? — Gold: No, rate of growth in adjusted EPS is expected to decelerate slightly from 3.6% in FY2022 to 3.5% in FY2023. — Judge: The candidate's headline answer is 'Yes, modestly' (4.0% midpoint vs 3.6%), which contradicts the gold 'No, decelerates to 3.5%'; the 3.5% operational figure appears only as a caveat, so the answer he
- **financebench_id_02119** (analysis, JPMORGAN_2021Q1_10Q, path deep) — *wrong section (gold page never read)*. Q: If JPM went bankrupted by the end by 2021 Q1 and liquidated all of its assets to pay its shareholders, how much could each shareholder get? — Gold: They could receive $66.56 per share. — Judge: The candidate's figure of $82.31 per share differs from the gold answer of $66.56 per share.

## C-v1: 7 failures

| Category | Count |
|---|---|
| wrong section (gold page never read) | 4 |
| reasoning / answer (gold page retrieved) | 1 |
| retrieval miss (gold page not in reranked chunks) | 1 |
| wrong document (gold filing not shortlisted) | 1 |

Examples:

- **financebench_id_00005** (analysis, CORNING_2022_10K, path deep) — *wrong section (gold page never read)*. Q: Does Corning have positive working capital based on FY2022 data? If working capital is not a useful or relevant metric for this company, then please state that  — Gold: Yes. Corning had a positive working capital amount of $831 million by FY 2022 close. This answer considers only operatin — Judge: Both answers say yes, but the candidate reports $2,278 million of working capital while the gold answer is $831 million, so the key figure differs. The candidate also says the evidence lacks total cur
- **financebench_id_00521** (lookup, ULTABEAUTY_2023_10K, path fast->deep) — *wrong section (gold page never read)*. Q: What are major acquisitions that Ulta Beauty has done in FY2023 and FY2022? — Gold: Ulta Beauty did not make any acquisitions in FY2023 and FY2022. — Judge: The candidate says the evidence cannot confirm whether any acquisition occurred in fiscal 2023 and that the cash flow statement is missing, so it hedges instead of stating the gold conclusion that the
- **financebench_id_00651** (analysis, JOHNSON_JOHNSON_2022Q4_EARNINGS, path fast) — *reasoning / answer (gold page retrieved)*. Q: Is growth in JnJ's adjusted EPS expected to accelerate in FY2023? — Gold: No, rate of growth in adjusted EPS is expected to decelerate slightly from 3.6% in FY2022 to 3.5% in FY2023. — Judge: The candidate answers 'Yes' (growth accelerating, 4% to 12.5%) while the gold answer is 'No' (3.6% in FY2022 to 3.5% in FY2023, a slight deceleration). It also hedges and says the evidence is missing.
- **financebench_id_02024** (lookup, VERIZON_2021_10K, path fast) — *retrieval miss (gold page not in reranked chunks)*. Q: As of FY 2021, how much did Verizon expect to pay for its retirees in 2024? — Gold: The estimated pension benefits were $1097 million, and the estimated health care and life insurance benefits were $862 m — Judge: The candidate says the FY 2021 evidence is missing and gives FY 2022 figures ($1,583M pension, $863M health care) instead of the gold $1,097M and $862M.
- **financebench_id_08135** (analysis, AMAZON_2017_10K, path deep) — *wrong document (gold filing not shortlisted)*. Q: What is Amazon's year-over-year change in revenue from FY2016 to FY2017 (in units of percents and round to one decimal place)? Calculate what was asked by utili — Gold: 30.8% — Judge: The candidate says the evidence lacks Amazon's FY2016 and FY2017 revenue and gives no figure, so it does not reach the gold answer of 30.8%.
