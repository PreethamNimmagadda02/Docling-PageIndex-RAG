"""Trimmed outline for the agent prompt (spec code): as many top levels as fit in max_nodes,
deeper levels collapsed into '+N subsections' markers the agent can expand."""
from __future__ import annotations

import heapq
import itertools

import config
from ingest.adapter import walk_nodes as _walk


def outline_for_prompt(structure: list, max_nodes: int = config.OUTLINE_MAX_NODES,
                       summary_words: int = config.OUTLINE_SUMMARY_WORDS) -> str:
    """Top level always shown; then the collapsed section with the most hidden subsections is
    expanded, repeatedly, whenever its children still fit in max_nodes lines. Sections left
    collapsed carry a '+N subsections' marker the agent expands with get_document_structure."""
    def hidden(n):
        return sum(1 for _ in _walk(n.get("nodes", [])))

    count, tie = len(structure), itertools.count()
    heap = [(-hidden(n), next(tie), n) for n in structure if n.get("nodes")]
    heapq.heapify(heap)
    expanded: set[int] = set()
    while heap:
        _, _, n = heapq.heappop(heap)
        kids = n["nodes"]
        if count + len(kids) > max_nodes:
            continue
        expanded.add(id(n))
        count += len(kids)
        for k in kids:
            if k.get("nodes"):
                heapq.heappush(heap, (-hidden(k), next(tie), k))

    lines: list[str] = []

    def render(nodes, d):
        for n in nodes:
            line = f'{"  " * d}[{n.get("node_id", "-")}] {n["title"]} (pp. {n["start_index"]}-{n["end_index"]})'
            if n.get("nodes") and id(n) not in expanded:
                line += f" +{hidden(n)} subsections"
            summary = n.get("summary") or n.get("prefix_summary") or ""
            if summary:
                line += " - " + " ".join(summary.split()[:summary_words])
            lines.append(line)
            if id(n) in expanded:
                render(n["nodes"], d + 1)

    render(structure, 0)
    return "\n".join(lines)


def find_node(structure: list, node_id: str) -> dict | None:
    return next((n for _, n in _walk(structure) if n.get("node_id") == node_id), None)


def heading_path(structure: list, node_id: str | None = None, page: int | None = None) -> str:
    """'PART II > ITEM 8 > NOTE 4' for a node id, or for the deepest section containing a page."""
    def rec(nodes, trail):
        for n in nodes:
            t = trail + [n["title"]]
            if node_id is not None and n.get("node_id") == node_id:
                return t
            if node_id is None and page is not None and n["start_index"] <= page <= n["end_index"]:
                return rec(n.get("nodes", []), t) or t
            if node_id is not None:
                r = rec(n.get("nodes", []), t)
                if r:
                    return r
        return None
    return " › ".join(rec(structure, []) or [])
