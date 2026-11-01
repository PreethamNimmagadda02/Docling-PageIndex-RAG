"""Context assembly: chunk hits -> block evidence; dedupe, budget in rank order, order by doc then page."""
from __future__ import annotations

import re

import config
from ingest.load import load_tree
from rag.db import connect
from rag.tree.outline import heading_path
from rag.tree.tools import page_markdown
from rag.types import Evidence

BLOCK_RE = re.compile(r'<block id="([^"]+)">(.*?)</block>', re.S)


def blocks_of(markdown: str) -> list[tuple[str, str]]:
    return BLOCK_RE.findall(markdown)


def page_blocks(need: set[tuple[str, int]]) -> dict[tuple[str, int], dict[str, str]]:
    """{(doc, page): {block ref: text}} for the requested pages."""
    return {(d, p): dict(blocks_of(m)) for d in {d for d, _ in need}
            for p, m in page_markdown(d, [q for dd, q in need if dd == d]).items()}


def hits_to_evidence(hits: list) -> list[Evidence]:
    """Render each chunk as the block-tagged Docling items it was built from (keeps block ids for citations)."""
    if not hits:
        return []
    with connect() as conn:
        refs = dict(conn.execute("SELECT chunk_id, refs FROM chunks WHERE chunk_id = ANY(%s)",
                                 ([h.chunk_id for h in hits],)).fetchall())
    md = page_blocks({(h.doc_id, p) for h in hits for p in h.pages})
    trees = {d: load_tree(d) for d in {h.doc_id for h in hits}}
    out = []
    for h in hits:
        by_ref: dict[str, tuple[int, str]] = {}
        for p in h.pages:
            for ref, txt in md.get((h.doc_id, p), {}).items():
                by_ref.setdefault(ref, (p, txt))
        heading = heading_path(trees[h.doc_id], node_id=h.node_id) if h.node_id else ""
        by_page: dict[int, list[str]] = {}
        for r in refs.get(h.chunk_id) or []:
            if r in by_ref:
                p, txt = by_ref[r]
                by_page.setdefault(p, []).append(f'<block id="{r}">{txt}</block>')
        if not by_page:  # no refs (old rows): fall back to the chunk text on its first page
            by_page = {min(h.pages) if h.pages else 1: [h.text]}
        for p in sorted(by_page):  # one Evidence per (chunk, page), in rank order
            out.append(Evidence(doc_id=h.doc_id, page=p, text="\n".join(by_page[p]), source="chunk", heading=heading))
    return out


def assemble(evidence: list[Evidence], budget_tokens: int = config.CONTEXT_TOKEN_BUDGET) -> tuple[str, dict]:
    """Returns (evidence_blocks string, included) with included = {"pages": {(doc, page)}, "blocks": {(doc, ref)}}.
    Evidence arrives in rank order and is admitted in that order until the token budget is spent;
    admitted evidence is deduped by block, merged per (doc, page), and shown by document then page."""
    seen: set[tuple[str, str]] = set()
    merged: dict[tuple[str, int], dict] = {}
    used = 0
    for ev in evidence:
        tagged = blocks_of(ev.text)
        blocks = [(r, t) for r, t in tagged if (ev.doc_id, r) not in seen] if tagged else [("", ev.text)]
        if not blocks:
            continue
        cost = sum(len(t) for _, t in blocks) // 4 + 40
        if used + cost > budget_tokens and merged:
            continue
        used += cost
        seen.update((ev.doc_id, r) for r, _ in blocks if r)
        slot = merged.setdefault((ev.doc_id, ev.page), {"heading": ev.heading, "notes": [], "blocks": []})
        slot["blocks"].extend(blocks)
        if ev.note:
            slot["notes"].append(ev.note)
    included = {"pages": set(merged), "blocks": {(d, r) for (d, _), s in merged.items() for r, _ in s["blocks"] if r}}
    parts = []
    for (doc_id, page) in sorted(merged):
        s = merged[(doc_id, page)]
        note = "".join(f"\n<note>{n}</note>" for n in s["notes"])
        body = "\n".join(f'<block id="{r}">{t}</block>' if r else t for r, t in s["blocks"])
        parts.append(f'<source doc="{doc_id}" page="{page}" section="{s["heading"].replace(chr(34), chr(39))}">{note}\n{body}\n</source>')
    return "\n\n".join(parts), included
