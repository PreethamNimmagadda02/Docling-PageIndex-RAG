"""Parse <cite/> tags, check each cited page/block was in the retrieved context, resolve block -> bbox."""
from __future__ import annotations

import re

from rag.db import connect
from rag.generate.assemble import blocks_of
from rag.types import Citation

CITE_RE = re.compile(r"<cite\b([^>]*?)/?>(?:</cite>)?")  # attributes in any order, either quote style
ATTR_RE = re.compile(r"(\w+)\s*=\s*[\"']([^\"']*)[\"']")
SENT_END = re.compile(r"(?<=[.!?:])\s+|\n+")


def parse_citations(answer: str) -> list[tuple[str, int, str | None, str]]:
    """[(doc, page, block, sentence)] in order of appearance."""
    out = []
    last = 0
    for m in CITE_RE.finditer(answer):
        before = CITE_RE.sub("", answer[last:m.start()])
        sents = [s for s in SENT_END.split(before.strip()) if s.strip()]
        sentence = sents[-1].strip() if sents else (out[-1][3] if out else "")
        attrs = dict(ATTR_RE.findall(m.group(1)))
        first = re.search(r"\d+", attrs.get("page", ""))  # page="41-43" -> 41
        page = int(first.group()) if first else 0
        out.append((attrs.get("doc", ""), page, attrs.get("block") or None, sentence))
        if before.strip():
            last = m.end()
    return out


def check_citations(answer: str, included: dict) -> list[Citation]:
    """Code check (one-week scope): every cited page, and block if given, must be in the context."""
    parsed = parse_citations(answer)
    if not parsed:
        return []
    keys = {(d, b) for d, _, b, _ in parsed if b}
    boxes: dict[tuple[str, str], tuple[int, list[float]]] = {}
    if keys:
        with connect() as conn:
            for d, r, p, bb in conn.execute(
                    "SELECT doc_id, ref, page_no, bbox FROM blocks WHERE (doc_id, ref) IN (SELECT * FROM unnest(%s::text[], %s::text[]))",
                    ([k[0] for k in keys], [k[1] for k in keys])).fetchall():
                boxes[(d, r)] = (p, list(bb))
    pages = included.get("pages", set())
    blocks = included.get("blocks", set())
    out = []
    for doc, page, block, sentence in parsed:
        if block:
            ok = (doc, block) in blocks
            if (doc, block) in boxes and boxes[(doc, block)][0] != page:
                page = boxes[(doc, block)][0]  # trust the block's real page
        else:
            ok = (doc, page) in pages
        bbox = boxes.get((doc, block))[1] if block and (doc, block) in boxes else None
        out.append(Citation(doc_id=doc, page=page, block=block, sentence=sentence, in_context=ok, bbox=bbox))
    _attach_block_text(out)
    return out


def _attach_block_text(cites: list[Citation]) -> None:
    need = {(c.doc_id, c.page) for c in cites if c.block}
    if not need:
        return
    with connect() as conn:
        md = {}
        for d in {d for d, _ in need}:
            for p, m in conn.execute("SELECT page_no, markdown FROM pages WHERE doc_id = %s AND page_no = ANY(%s)",
                                     (d, [p for dd, p in need if dd == d])).fetchall():
                md[(d, p)] = dict(blocks_of(m))
    for c in cites:
        if c.block:
            c.block_text = md.get((c.doc_id, c.page), {}).get(c.block)


def render(answer: str, cites: list[Citation]) -> str:
    """Replace <cite/> tags with [n] markers (n = index into cites, de-duplicated by doc/page/block)."""
    keys: list[tuple] = []
    it = iter(cites)

    def sub(_m):
        c = next(it, None)
        if c is None:
            return ""
        k = (c.doc_id, c.page, c.block)
        if k not in keys:
            keys.append(k)
        return f"[{keys.index(k) + 1}]"
    return CITE_RE.sub(sub, answer)
