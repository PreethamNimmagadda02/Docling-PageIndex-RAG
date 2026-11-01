"""Haiku node summaries (spec prompt) and a one-paragraph description per document.

Runs after load; reads page text from Postgres and writes `summary` into each tree node.
Requests are cached by the LLM wrapper (key = model + prompt), so re-runs cost nothing.
"""
from __future__ import annotations

import asyncio
import re

import config
from ingest.adapter import walk_nodes
from ingest.load import doc_title, load_tree, update_tree
from rag import llm
from rag.db import connect

SECTION_CHARS = 8_000  # ~2k tokens of section text per summary call

NODE_PROMPT = """Summarize this section of "{doc_title}" in at most 40 words for someone deciding whether to read it.
Name the specific figures, tables, entities and periods it covers. Do not interpret or add facts.

Section: {title} (pages {start}-{end})
{section_text}"""

DOC_PROMPT = """Describe this document in at most 60 words for someone choosing which filing to search.
Name the company, form type, fiscal period, and the main kinds of content (statements, segments, notes).
Do not add facts that are not shown.

Document: {doc_title} ({num_pages} pages)
Outline:
{outline}

First page text:
{first_page}"""

_TAG = re.compile(r"</?block[^>]*>")


def strip_tags(md: str) -> str:
    return _TAG.sub("", md)


def _page_texts(doc_id: str) -> dict[int, str]:
    with connect() as conn:
        rows = conn.execute("SELECT page_no, markdown FROM pages WHERE doc_id = %s", (doc_id,)).fetchall()
    return {p: strip_tags(m) for p, m in rows}


def section_text(node: dict, pages: dict[int, str]) -> str:
    text = "\n".join(pages.get(p, "") for p in range(node["start_index"], node["end_index"] + 1))
    title = node["title"].split(" (pp.")[0]
    i = text.find(title[:40])  # start at the heading when it is on the first page
    if 0 < i < len(text) // 2:
        text = text[i:]
    return text[:SECTION_CHARS]


async def summarize_doc(doc_id: str) -> dict:
    title, _ = doc_title(doc_id)
    tree = load_tree(doc_id)
    pages = _page_texts(doc_id)
    nodes = [n for _, n in walk_nodes(tree)]

    async def one(n: dict) -> None:
        if n.get("summary"):
            return
        prompt = NODE_PROMPT.format(doc_title=title, title=n["title"], start=n["start_index"],
                                    end=n["end_index"], section_text=section_text(n, pages))
        r = await llm.acomplete([{"role": "user", "content": prompt}], model=config.FAST_MODEL,
                                max_tokens=200, thinking="disabled", tag="summary")
        n["summary"] = " ".join(r.text.split())

    await asyncio.gather(*(one(n) for n in nodes))
    outline = "\n".join(f'{"  " * d}{n["title"]} (pp. {n["start_index"]}-{n["end_index"]})'
                        for d, n in walk_nodes(tree) if d <= 1)[:4000]
    r = await llm.acomplete([{"role": "user", "content": DOC_PROMPT.format(
        doc_title=title, num_pages=len(pages), outline=outline, first_page=pages.get(1, "")[:3000])}],
        model=config.FAST_MODEL, max_tokens=200, thinking="disabled", tag="description")
    update_tree(doc_id, tree, " ".join(r.text.split()))
    return {"doc_id": doc_id, "nodes": len(nodes), "description": r.text[:120]}
