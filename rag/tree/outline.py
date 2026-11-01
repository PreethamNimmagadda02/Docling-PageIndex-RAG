"""Trimmed outline for the agent prompt (spec code): as many top levels as fit in max_nodes,
deeper levels collapsed into '+N subsections' markers the agent can expand."""
from __future__ import annotations

import config
from ingest.adapter import walk_nodes as _walk


def outline_for_prompt(structure: list, max_nodes: int = config.OUTLINE_MAX_NODES,
                       summary_words: int = config.OUTLINE_SUMMARY_WORDS) -> str:
    nodes = list(_walk(structure))
    depth = 0
    while any(d > depth for d, _ in nodes) and sum(d <= depth + 1 for d, _ in nodes) <= max_nodes:
        depth += 1
    lines = []
    for d, n in nodes:
        if d > depth:
            continue
        line = f'{"  " * d}[{n.get("node_id", "-")}] {n["title"]} (pp. {n["start_index"]}-{n["end_index"]})'
        hidden = sum(1 for _ in _walk(n.get("nodes", []))) if d == depth else 0
        if hidden:
            line += f" +{hidden} subsections"
        summary = n.get("summary") or n.get("prefix_summary") or ""
        if summary:
            line += " - " + " ".join(summary.split()[:summary_words])
        lines.append(line)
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
