"""PageIndex's tool contract over Postgres. Read-only, scoped to the shortlist on the server."""
from __future__ import annotations

import re

import config
from ingest.load import load_tree
from rag.db import connect
from rag.tree.outline import find_node, outline_for_prompt


class ToolError(ValueError):
    pass


def _check(doc_id: str, allowed: set[str] | None) -> None:
    if allowed is not None and doc_id not in allowed:
        raise ToolError(f"document {doc_id!r} is not in the shortlist")


def get_document_structure(doc_id: str, node_id: str | None = None, *, allowed: set[str] | None = None) -> str:
    """The trimmed outline of a document, or of one section's children."""
    _check(doc_id, allowed)
    tree = load_tree(doc_id)
    if node_id:
        node = find_node(tree, node_id)
        if node is None:
            raise ToolError(f"no section with node_id {node_id!r}")
        if not node.get("nodes"):
            return f"[{node_id}] {node['title']} has no subsections; read pages {node['start_index']}-{node['end_index']}."
        tree = node["nodes"]
    return outline_for_prompt(tree)


def parse_pages(spec: str, max_pages: int = config.MAX_PAGES_PER_CALL) -> list[int]:
    """'41-43' / '41,43' / '41' -> [41, 42, 43]; at most max_pages."""
    pages: list[int] = []
    for part in re.split(r"[,\s]+", str(spec).strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            pages.extend(range(min(a, b), max(a, b) + 1))
        elif part.isdigit():
            pages.append(int(part))
        else:
            raise ToolError(f"cannot read pages {spec!r}; use a form like '41-43'")
    pages = list(dict.fromkeys(pages))
    if not pages:
        raise ToolError("no pages given")
    if len(pages) > max_pages:
        raise ToolError(f"at most {max_pages} pages per call (asked for {len(pages)})")
    return pages


def get_page_content(doc_id: str, pages: str, *, allowed: set[str] | None = None) -> tuple[str, list[int]]:
    """Block-tagged text of up to MAX_PAGES_PER_CALL pages."""
    _check(doc_id, allowed)
    nums = parse_pages(pages)
    with connect() as conn:
        rows = dict(conn.execute("SELECT page_no, markdown FROM pages WHERE doc_id = %s AND page_no = ANY(%s)",
                                 (doc_id, nums)).fetchall())
        n_pages = conn.execute("SELECT num_pages FROM documents WHERE doc_id = %s", (doc_id,)).fetchone()[0]
    missing = [p for p in nums if p not in rows]
    if missing and len(missing) == len(nums):
        raise ToolError(f"pages {missing} do not exist (document has {n_pages} pages)")
    out = [f'<page number="{p}">\n{rows[p]}\n</page>' for p in nums if p in rows]
    return "\n".join(out), [p for p in nums if p in rows]


def page_markdown(doc_id: str, pages: list[int]) -> dict[int, str]:
    with connect() as conn:
        return dict(conn.execute("SELECT page_no, markdown FROM pages WHERE doc_id = %s AND page_no = ANY(%s)",
                                 (doc_id, pages)).fetchall())


TOOL_SCHEMAS = [
    {"name": "get_document_structure",
     "description": "Expand a collapsed section of the outline: returns its subsections with node ids, page ranges and summaries.",
     "input_schema": {"type": "object", "properties": {"node_id": {"type": "string", "description": "node id from the outline, e.g. '0150'"}},
                      "required": ["node_id"], "additionalProperties": False},
     "strict": True},
    {"name": "get_page_content",
     "description": "Read up to 3 pages of the document, e.g. '41-43' or '54'. Text arrives in <block id=\"...\"> tags.",
     "input_schema": {"type": "object", "properties": {"pages": {"type": "string", "description": "page range such as '41-43'"}},
                      "required": ["pages"], "additionalProperties": False},
     "strict": True},
]
