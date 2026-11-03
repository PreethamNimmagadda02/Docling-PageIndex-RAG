"""The primary financial statements of a filing, found by section title, as extra evidence for the deep path
(the FILINGS profile only: rag/profiles.py).

Ratio and judgement questions ("is it capital intensive", "quick ratio") need inputs from the income statement,
balance sheet and cash-flow statement; the tree agent often reads only the page that names the metric and then
reports the inputs as missing. Statements are located in the tree, not by search, so no query is involved.
"""
from __future__ import annotations

import re

import config
from ingest.adapter import walk_nodes
from ingest.load import load_tree
from rag.tree.tools import page_markdown
from rag.types import Evidence

KINDS = {
    "income": re.compile(r"consolidated\s+(statements?\s+of\s+(operations|income|earnings)|income\s+statements?)", re.I),
    "balance": re.compile(r"consolidated\s+(balance\s+sheets?|statements?\s+of\s+financial\s+position)", re.I),
    "cash": re.compile(r"consolidated\s+statements?\s+of\s+cash\s+flows?", re.I),
}
NOT_A_STATEMENT = re.compile(r"\b(on|of|in|from|to)\s+the\s+consolidated|selected|analysis|impact|off-balance|"
                             r"fair value|changes|average|note\b|supplemental|parent|guarantor", re.I)
PAGES_PER_STATEMENT = 2


def statement_pages(doc_id: str) -> list[int]:
    """First tree section of each kind (income, balance sheet, cash flows) whose title is the statement itself."""
    first: dict[str, tuple[int, int]] = {}
    for _, n in walk_nodes(load_tree(doc_id)):
        for kind, pat in KINDS.items():
            if kind not in first and pat.search(n["title"]) and not NOT_A_STATEMENT.search(n["title"]):
                first[kind] = (n["start_index"], n["end_index"])
    return sorted({p for s, e in first.values() for p in range(s, min(e, s + PAGES_PER_STATEMENT - 1) + 1)})


def statement_evidence(doc_ids: list[str]) -> list[Evidence]:
    out = []
    for d in doc_ids[:config.STATEMENT_DOCS]:
        md = page_markdown(d, statement_pages(d))
        out += [Evidence(doc_id=d, page=p, text=md[p], source="statements", heading="Financial statements")
                for p in sorted(md)]
    return out
