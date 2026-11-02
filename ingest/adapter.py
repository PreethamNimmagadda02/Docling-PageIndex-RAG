"""DoclingDocument -> PageIndex-format tree, block-tagged page text, block boxes, item->node map.

Core is the spec's adapter. Additions (see ledger rulings):
  * a "Front matter" node for items before the first heading, so every item/chunk has a section;
  * a tree-quality score; documents with fewer than MIN_HEADS usable headings fall back to page windows;
  * a post-pass that splits oversized leaves (> LEAF_SPLIT_PAGES pages AND > LEAF_SPLIT_TOKENS tokens)
    into page windows, remapping their items to the window nodes.
"""
from __future__ import annotations

import re
from typing import Any, Iterator

from docling_core.types.doc import DoclingDocument, SectionHeaderItem, TableItem, TitleItem

import config

WINDOW_PAGES = 5   # page-window size for split leaves and the no-headings fallback
MIN_HEADS = 3      # fewer usable headings than this -> page-window fallback


# Numbered SEC headings that own the unnumbered siblings following them when Docling leaves them flat.
NUMBERED = [re.compile(r"^item\s+\d+[a-z]?\b", re.I), re.compile(r"^note\s+\d+\b", re.I)]


def _span_end(n: dict) -> int:
    return max([n["end_index"], *(_span_end(c) for c in n.get("nodes", []))])


def nest_numbered(nodes: list) -> None:
    """Within any sibling list holding at least two 'Item N.' (then 'Note N') headings, move the
    unnumbered siblings that follow a numbered heading under it. Applied recursively."""
    for pattern in NUMBERED:
        if sum(bool(pattern.match(n["title"])) for n in nodes) >= 2:
            out, owner = [], None
            for n in nodes:
                if pattern.match(n["title"]):
                    owner = n
                    out.append(n)
                elif owner is not None and not any(p.match(n["title"]) for p in NUMBERED[:NUMBERED.index(pattern)]):
                    owner["nodes"].append(n)
                    owner["end_index"] = max(owner["end_index"], _span_end(n))
                else:
                    out.append(n)
            nodes[:] = out
    for n in nodes:
        if n.get("nodes"):
            nest_numbered(n["nodes"])
            n["end_index"] = max(n["end_index"], _span_end(n))


def walk_nodes(nodes: list, depth: int = 0) -> Iterator[tuple[int, dict]]:
    for n in nodes:
        yield depth, n
        yield from walk_nodes(n.get("nodes", []), depth + 1)


def page_map(doc: DoclingDocument, window_tokens: int = 800) -> dict[str, int]:
    """Item ref -> page. Real pages where Docling records them (PDF, images);
    virtual pages of about window_tokens, in reading order, for DOCX, HTML, email."""
    paginated = doc.num_pages() > 0
    pages, page, used = {}, 1, 0
    for item, _ in doc.iterate_items():
        if paginated:
            prov = getattr(item, "prov", None)
            page = prov[0].page_no if prov else page
        else:
            used += len(getattr(item, "text", "") or "") // 4  # rough token count
            if used > window_tokens:
                page, used = page + 1, 0
        pages[item.self_ref] = page
    return pages


def _window_nodes(start: int, end: int, prefix: str, title: str | None) -> list[dict]:
    out = []
    for k, s in enumerate(range(start, end + 1, WINDOW_PAGES)):
        e = min(s + WINDOW_PAGES - 1, end)
        t = f"{title} (pp. {s}-{e})" if title else f"Pages {s}-{e}"
        out.append({"title": t, "node_id": f"{prefix}{k:02d}" if title else f"{k:04d}",
                    "docling_ref": None, "start_index": s, "end_index": e, "nodes": []})
    return out


def docling_to_pageindex(doc: DoclingDocument) -> dict:
    """Tree, block-tagged page text, block boxes and an item->node map from one DoclingDocument."""
    page_of = page_map(doc)
    last_page = max([*page_of.values(), doc.num_pages(), 1])
    heads, blocks, item_node, pre_heading = [], [], {}, []
    page_text: dict[int, list[str]] = {p: [] for p in range(1, last_page + 1)}
    tokens_on: dict[int, int] = {p: 0 for p in range(1, last_page + 1)}

    for item, _ in doc.iterate_items():
        ref, p = item.self_ref, page_of[item.self_ref]
        if isinstance(item, (TitleItem, SectionHeaderItem)) and item.text.strip():
            level = 0 if isinstance(item, TitleItem) else item.level
            heads.append({"title": " ".join(item.text.split()), "level": level, "page": p, "ref": ref})
        if heads:  # the latest heading is the innermost section holding this item
            item_node[ref] = f"{len(heads) - 1:04d}"
        else:
            pre_heading.append(ref)
        text = item.export_to_markdown(doc) if isinstance(item, TableItem) else getattr(item, "text", "")
        if text:  # every block carries its Docling ref, for block-level citations
            page_text[p].append(f'<block id="{ref}">{text}</block>')
            tokens_on[p] += len(text) // 4
        prov = getattr(item, "prov", None)
        if prov and prov[0].page_no in doc.pages:  # box as fractions of the page, origin top-left
            size = doc.pages[prov[0].page_no].size
            box = prov[0].bbox.to_top_left_origin(page_height=size.height).normalized(size)
            blocks.append({"ref": ref, "page_no": prov[0].page_no,
                           "bbox": [round(v, 4) for v in box.as_tuple()]})

    root: list[dict] = []
    stack: list[tuple[int, dict]] = []
    for i, h in enumerate(heads):
        # A section ends where the next heading at the same or a higher level starts.
        nxt = next((x["page"] for x in heads[i + 1:] if x["level"] <= h["level"]), last_page)
        node = {"title": h["title"], "node_id": f"{i:04d}", "docling_ref": h["ref"],
                "start_index": h["page"], "end_index": max(h["page"], nxt), "nodes": []}
        while stack and stack[-1][0] >= h["level"]:
            stack.pop()
        (stack[-1][1]["nodes"] if stack else root).append(node)
        stack.append((h["level"], node))

    nest_numbered(root)
    leaves = [n for _, n in walk_nodes(root) if not n["nodes"]]
    quality: dict[str, Any] = {
        "n_heads": len(heads),
        "depth": max((d for d, _ in walk_nodes(root)), default=-1) + 1,
        "max_leaf_share": round(max(((n["end_index"] - n["start_index"] + 1) / last_page for n in leaves),
                                    default=1.0), 3),
        "fallback": None, "split_leaves": 0,
    }

    if len(heads) < MIN_HEADS and last_page > 3:
        # No usable headings: page-window nodes, items mapped by page.
        quality["fallback"] = "page_windows"
        root = _window_nodes(1, last_page, "", None)
        by_page = {p: n["node_id"] for n in root for p in range(n["start_index"], n["end_index"] + 1)}
        item_node = {ref: by_page[p] for ref, p in page_of.items()}
    else:
        if pre_heading:
            first_page = heads[0]["page"] if heads else last_page
            root.insert(0, {"title": "Front matter", "node_id": "front", "docling_ref": None,
                            "start_index": 1, "end_index": max(1, first_page), "nodes": []})
            for ref in pre_heading:
                item_node[ref] = "front"
        # Post-pass: split oversized leaves into page windows (deterministic, no LLM).
        head_refs = {h["ref"] for h in heads}
        for _, n in list(walk_nodes(root)):
            span = n["end_index"] - n["start_index"] + 1
            toks = sum(tokens_on[p] for p in range(n["start_index"], n["end_index"] + 1))
            if n["nodes"] or span <= config.LEAF_SPLIT_PAGES or toks <= config.LEAF_SPLIT_TOKENS:
                continue
            n["nodes"] = _window_nodes(n["start_index"], n["end_index"], n["node_id"] + ".", n["title"])
            quality["split_leaves"] += 1
            by_page = {p: c["node_id"] for c in n["nodes"] for p in range(c["start_index"], c["end_index"] + 1)}
            for ref, nid in list(item_node.items()):
                if nid == n["node_id"] and ref not in head_refs:
                    item_node[ref] = by_page.get(page_of[ref], nid)

    pages = [{"page_index": p, "markdown": "\n".join(page_text[p])} for p in page_text]
    return {"doc_name": doc.name, "structure": root, "pages": pages, "blocks": blocks,
            "item_node": item_node, "quality": quality}
