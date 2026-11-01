"""The one-week corpus: the 20 FinanceBench filings with the most questions (spec, Evaluation)."""
DOC_IDS = [
    "AMD_2022_10K", "BOEING_2022_10K", "AMERICANEXPRESS_2022_10K", "PEPSICO_2022_10K",
    "ULTABEAUTY_2023Q4_EARNINGS", "AMCOR_2023_10K", "MGMRESORTS_2022Q4_EARNINGS",
    "JOHNSON_JOHNSON_2023_8K_dated-2023-08-30", "BESTBUY_2024Q2_10Q", "Pfizer_2023Q2_10Q",
    "BESTBUY_2023_10K", "3M_2023Q2_10Q", "VERIZON_2022_10K", "PFIZER_2021_10K",
    "JOHNSON_JOHNSON_2022_10K", "CVSHEALTH_2022_10K", "3M_2022_10K", "AES_2022_10K",
    "AMCOR_2023Q4_EARNINGS", "PEPSICO_2023Q1_EARNINGS",
]

COMPANY = {
    "AMD": "AMD", "BOEING": "Boeing", "AMERICANEXPRESS": "American Express", "PEPSICO": "PepsiCo",
    "ULTABEAUTY": "Ulta Beauty", "AMCOR": "Amcor", "MGMRESORTS": "MGM Resorts", "JOHNSON_JOHNSON": "Johnson & Johnson",
    "BESTBUY": "Best Buy", "Pfizer": "Pfizer", "PFIZER": "Pfizer", "3M": "3M", "VERIZON": "Verizon",
    "CVSHEALTH": "CVS Health", "AES": "AES",
}

# Fresh held-out test (added after the v1 report run): the 12 remaining FinanceBench filings with two
# questions each. Never used for tuning; run once for the improved system.
FRESH_DOC_IDS = [
    "3M_2018_10K", "ACTIVISIONBLIZZARD_2019_10K", "ADOBE_2022_10K", "AMAZON_2017_10K", "BLOCK_2020_10K",
    "CORNING_2022_10K", "GENERALMILLS_2020_10K", "JOHNSON_JOHNSON_2022Q4_EARNINGS", "JPMORGAN_2021Q1_10Q",
    "PEPSICO_2023_8K_dated-2023-05-30", "ULTABEAUTY_2023_10K", "VERIZON_2021_10K",
]
COMPANY.update({"ACTIVISIONBLIZZARD": "Activision Blizzard", "ADOBE": "Adobe", "AMAZON": "Amazon", "BLOCK": "Block",
                "CORNING": "Corning", "GENERALMILLS": "General Mills", "JPMORGAN": "JPMorgan Chase"})
