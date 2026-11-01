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
MIN_BODY_CHARS = 120   # a heading followed straight by a subheading has nothing to summarize

NODE_PROMPT = """Summarize this section of "{doc_title}" in at most 40 words for someone deciding whether to read it.
Start with the content itself: do not repeat the company, the document, the page numbers or the section title.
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


def _page_markdown(doc_id: str) -> dict[int, str]:
    with connect() as conn:
        return dict(conn.execute("SELECT page_no, markdown FROM pages WHERE doc_id = %s", (doc_id,)).fetchall())


def section_texts(tree: list, pages_md: dict[int, str], limit: int = SECTION_CHARS) -> dict[str, str]:
    """node_id -> plain text of the section: from its own heading block to the heading block of the next
    section outside its subtree (Docling refs make the cut exact); nodes without a heading ref (page
    windows) use their page range."""
    order = [n for _, n in walk_nodes(tree)]
    size = {id(n): sum(1 for _ in walk_nodes(n.get("nodes", []))) for n in order}
    out = {}
    for i, n in enumerate(order):
        raw = "\n".join(pages_md.get(p, "") for p in range(n["start_index"], n["end_index"] + 1))
        start = 0
        if n.get("docling_ref"):
            k = raw.find(f'<block id="{n["docling_ref"]}">')
            start = max(k, 0)
        end = len(raw)
        nxt = next((m["docling_ref"] for m in order[i + 1 + size[id(n)]:] if m.get("docling_ref")), None)
        if nxt:
            k = raw.find(f'<block id="{nxt}">', start + 1)
            if k != -1:
                end = k
        out[n["node_id"]] = " ".join(strip_tags(raw[start:end]).split())[:limit]
    return out


NOT_A_SUMMARY = re.compile(r"^(I (don't|do not|can't|cannot|can not|am unable|'m unable|need)|Please (paste|provide))", re.I)


def clean_summary(text: str) -> str:
    """Drop replies that ask for the text instead of summarizing it (blank beats misleading)."""
    t = " ".join(text.split())
    return "" if NOT_A_SUMMARY.match(t) else t


def has_body(text: str, title: str) -> bool:
    body = text[len(title):] if text.startswith(title) else text
    return len(body.strip()) >= MIN_BODY_CHARS


async def summarize_doc(doc_id: str) -> dict:
    title, _ = doc_title(doc_id)
    tree = load_tree(doc_id)
    pages_md = _page_markdown(doc_id)
    texts = section_texts(tree, pages_md)
    nodes = [n for _, n in walk_nodes(tree)]

    async def one(n: dict) -> None:
        if n.get("summary_v") == 2:
            return
        if not has_body(texts[n["node_id"]], " ".join(n["title"].split())):
            n["summary"], n["summary_v"] = "", 2  # title only: the outline shows its subsections instead
            return
        prompt = NODE_PROMPT.format(doc_title=title, title=n["title"], start=n["start_index"],
                                    end=n["end_index"], section_text=texts[n["node_id"]])
        r = await llm.acomplete([{"role": "user", "content": prompt}], model=config.FAST_MODEL,
                                max_tokens=200, thinking="disabled", tag="summary")
        n["summary"], n["summary_v"] = clean_summary(r.text), 2

    await asyncio.gather(*(one(n) for n in nodes))
    outline = "\n".join(f'{"  " * d}{n["title"]} (pp. {n["start_index"]}-{n["end_index"]})'
                        for d, n in walk_nodes(tree) if d <= 1)[:4000]
    r = await llm.acomplete([{"role": "user", "content": DOC_PROMPT.format(
        doc_title=title, num_pages=len(pages_md), outline=outline,
        first_page=strip_tags(pages_md.get(1, ""))[:3000])}],
        model=config.FAST_MODEL, max_tokens=200, thinking="disabled", tag="description")
    update_tree(doc_id, tree, " ".join(r.text.split()))
    return {"doc_id": doc_id, "nodes": len(nodes), "description": r.text[:120]}
