"""Haiku node summaries (spec prompt) and a one-paragraph description per document.

Runs after load; reads page text from Postgres and writes `summary` into each tree node.
Requests are cached by the LLM wrapper (key = model + prompt), so re-runs cost nothing.
"""
from __future__ import annotations

import asyncio
import random
import re

import config
from ingest.adapter import walk_nodes
from ingest.load import doc_title, load_tree, update_tree
from rag import llm
from rag.db import connect

SECTION_CHARS = 8_000  # ~2k tokens of section text per summary call
RETRY_WAITS = (20, 60, 120)  # seconds before each retry of a failed call: the API client's own quick retries cannot
#                              ride out a busy minute, which a document with hundreds of sections runs into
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

# Uploaded PDFs are not necessarily filings, so they get a neutral prompt (the filing prompt above is unchanged).
DOC_PROMPT_GENERIC = """Describe this document in at most 60 words for someone choosing which document to search.
Say what kind of document it is, who wrote it or what it is about, its date or period if shown, and its main topics.
Do not add facts that are not shown.

Document: {doc_title} ({num_pages} pages)
Outline:
{outline}

First page text:
{first_page}"""


def strip_tags(md: str) -> str:
    return re.sub(r"</?block[^>]*>", "", md)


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
        start = max(raw.find(f'<block id="{n["docling_ref"]}">'), 0) if n.get("docling_ref") else 0
        nxt = next((m["docling_ref"] for m in order[i + 1 + size[id(n)]:] if m.get("docling_ref")), None)
        end = raw.find(f'<block id="{nxt}">', start + 1) if nxt else -1
        out[n["node_id"]] = " ".join(strip_tags(raw[start:] if end == -1 else raw[start:end]).split())[:limit]
    return out


NOT_A_SUMMARY = re.compile(r"^(I (don't|do not|can't|cannot|can not|am unable|'m unable|need)|Please (paste|provide))", re.I)


def clean_summary(text: str) -> str:
    """Drop replies that ask for the text instead of summarizing it (blank beats misleading)."""
    t = " ".join(text.split())
    t = re.sub(r"^[^*]{0,160}\*\*Description:?\*\*:?\s*", "", t)  # "I'll describe it from the outline. **Description:** <text>"
    return "" if NOT_A_SUMMARY.match(t) else t


def fallback_description(title: str, num_pages: int, tree: list) -> str:
    """Used when the model declines to describe the document: its title, size and top-level sections."""
    heads = [n["title"] for d, n in walk_nodes(tree) if d == 0][:6]
    return f"{title} ({num_pages} pages)." + (f" Sections: {'; '.join(heads)}." if heads else "")


def has_body(text: str, title: str) -> bool:
    body = text[len(title):] if text.startswith(title) else text
    return len(body.strip()) >= MIN_BODY_CHARS


def _stored_title(doc_id: str) -> str:
    """The title chosen at upload time (an upload's id says nothing about it); filings derive theirs from the id."""
    if not doc_id.startswith(config.UPLOAD_PREFIX):
        return doc_title(doc_id)[0]
    with connect() as conn:
        row = conn.execute("SELECT title FROM documents WHERE doc_id = %s", (doc_id,)).fetchone()
    return row[0] if row else doc_title(doc_id)[0]


async def _ask(prompt: str, max_tokens: int, tag: str) -> llm.LLMResult:
    """One Haiku call. A failure (rate limit, overload, timeout) is retried after a growing, jittered wait; running out
    of budget or a missing key is not retried, because every other call would fail the same way."""
    for wait in (*RETRY_WAITS, None):
        try:
            return await llm.acomplete([{"role": "user", "content": prompt}], model=config.FAST_MODEL,
                                       max_tokens=max_tokens, thinking="disabled", tag=tag)
        except (llm.SpendCapExceeded, llm.LLMUnavailable):
            raise
        except Exception:
            if wait is None:
                raise
            await asyncio.sleep(wait * (0.5 + random.random()))  # jitter: a burst of failures must not retry in lockstep
    raise RuntimeError("unreachable")


async def summarize_doc(doc_id: str, title: str | None = None) -> dict:
    """Summaries are independent: a section whose call keeps failing is left without one (and is picked up by the next
    run, which skips the finished ones) instead of discarding every other summary. Returns the number left unsummarized."""
    title = title or _stored_title(doc_id)
    tree = load_tree(doc_id)
    pages_md = _page_markdown(doc_id)
    texts = section_texts(tree, pages_md)
    nodes = [n for _, n in walk_nodes(tree)]
    failed: list[str] = []

    async def one(n: dict) -> None:
        if n.get("summary_v") == 2:
            return
        if not has_body(texts[n["node_id"]], n["title"]):
            n["summary"], n["summary_v"] = "", 2  # title only: the outline shows its subsections instead
            return
        prompt = NODE_PROMPT.format(doc_title=title, title=n["title"], start=n["start_index"],
                                    end=n["end_index"], section_text=texts[n["node_id"]])
        try:
            r = await _ask(prompt, 200, "summary")
        except (llm.SpendCapExceeded, llm.LLMUnavailable):
            raise
        except Exception:
            failed.append(n["node_id"])
            return
        n["summary"], n["summary_v"] = clean_summary(r.text), 2

    for err in await asyncio.gather(*(one(n) for n in nodes), return_exceptions=True):
        if isinstance(err, BaseException):
            raise err  # out of budget or no key stops the run; so would a bug
    outline = "\n".join(f'{"  " * d}{n["title"]} (pp. {n["start_index"]}-{n["end_index"]})'
                        for d, n in walk_nodes(tree) if d <= 1)[:4000]
    prompt = DOC_PROMPT_GENERIC if doc_id.startswith(config.UPLOAD_PREFIX) else DOC_PROMPT
    try:
        r = await _ask(prompt.format(doc_title=title, num_pages=len(pages_md), outline=outline,
                                     first_page=strip_tags(pages_md.get(1, ""))[:3000]), 200, "description")
        description = clean_summary(r.text)
    except (llm.SpendCapExceeded, llm.LLMUnavailable):
        raise
    except Exception:
        description = ""
    description = description or fallback_description(title, len(pages_md), tree)
    update_tree(doc_id, tree, description)
    return {"doc_id": doc_id, "nodes": len(nodes), "failed": len(failed), "description": description[:120]}
