"""Adapter tests: synthetic DoclingDocuments always; real parsed filings when present."""
from __future__ import annotations

import re

import pytest
from docling_core.types.doc import (
    BoundingBox, CoordOrigin, DocItemLabel, DoclingDocument, ProvenanceItem, Size,
)

import config
from ingest.adapter import docling_to_pageindex, page_map, walk_nodes


def _prov(page):
    return ProvenanceItem(page_no=page, charspan=(0, 1),
                          bbox=BoundingBox(l=50, t=700, r=550, b=680, coord_origin=CoordOrigin.BOTTOMLEFT))


def _synthetic(paginated: bool = True) -> DoclingDocument:
    pages = 6
    doc = DoclingDocument(name="synth")
    if paginated:
        for p in range(1, pages + 1):
            doc.add_page(page_no=p, size=Size(width=600, height=800))
    P = _prov if paginated else (lambda p: None)
    doc.add_text(label=DocItemLabel.PARAGRAPH, text="cover page text", prov=P(1))
    doc.add_title(text="Annual Report", prov=P(1))
    doc.add_heading(text="Part I", level=1, prov=P(2))
    doc.add_heading(text="Item 1. Business", level=2, prov=P(2))
    doc.add_text(label=DocItemLabel.PARAGRAPH, text="business text " * 50, prov=P(2))
    doc.add_heading(text="Item 1A. Risk Factors", level=2, prov=P(3))
    doc.add_text(label=DocItemLabel.PARAGRAPH, text="risk text " * 50, prov=P(4))
    doc.add_heading(text="Part II", level=1, prov=P(5))
    doc.add_text(label=DocItemLabel.PARAGRAPH, text="financial text " * 50, prov=P(pages))
    return doc


def test_tree_shape_and_ranges_paginated():
    r = docling_to_pageindex(_synthetic())
    titles = [n["title"] for n in r["structure"]]
    # front matter node first, then the title node that holds the two parts
    assert titles[0] == "Front matter"
    title_node = r["structure"][1]
    assert title_node["title"] == "Annual Report"
    assert [n["title"] for n in title_node["nodes"]] == ["Part I", "Part II"]
    part1 = title_node["nodes"][0]
    assert [n["title"] for n in part1["nodes"]] == ["Item 1. Business", "Item 1A. Risk Factors"]
    for _, n in walk_nodes(r["structure"]):
        assert 1 <= n["start_index"] <= n["end_index"] <= 6
    # a section ends where the next heading at the same or higher level starts
    business, risk = part1["nodes"]
    assert (business["start_index"], business["end_index"]) == (2, 3)
    assert (risk["start_index"], risk["end_index"]) == (3, 5)
    assert part1["end_index"] == 5
    assert r["structure"][1]["end_index"] == 6


def test_every_item_linked_and_pages_block_tagged():
    doc = _synthetic()
    r = docling_to_pageindex(doc)
    node_ids = {n["node_id"] for _, n in walk_nodes(r["structure"])}
    for item, _ in doc.iterate_items():
        assert r["item_node"][item.self_ref] in node_ids
    # pre-heading cover text belongs to the front-matter node
    assert r["item_node"]["#/texts/0"] == r["structure"][0]["node_id"]
    p2 = next(p for p in r["pages"] if p["page_index"] == 2)["markdown"]
    assert '<block id="#/texts/3">Item 1. Business</block>' in p2
    # bboxes are fractions of the page with a top-left origin
    b = next(b for b in r["blocks"] if b["ref"] == "#/texts/0")
    x0, y0, x1, y1 = b["bbox"]
    assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1
    assert y0 == pytest.approx(0.125, abs=1e-3)  # top=700 of 800 -> 100/800 from the top


def test_non_paginated_gets_virtual_pages():
    doc = _synthetic(paginated=False)
    pm = page_map(doc, window_tokens=100)
    assert max(pm.values()) > 1
    r = docling_to_pageindex(doc)
    assert r["blocks"] == []
    assert all(n["start_index"] >= 1 for _, n in walk_nodes(r["structure"]))


def test_oversized_leaf_split_into_page_windows():
    doc = DoclingDocument(name="big")
    for p in range(1, 41):
        doc.add_page(page_no=p, size=Size(width=600, height=800))
    doc.add_heading(text="Intro", level=1, prov=_prov(1))
    doc.add_heading(text="Notes", level=1, prov=_prov(2))
    for p in range(2, 41):
        doc.add_text(label=DocItemLabel.PARAGRAPH, text="note words " * 400, prov=_prov(p))
    doc.add_heading(text="Signatures", level=1, prov=_prov(40))
    r = docling_to_pageindex(doc)
    notes = next(n for n in r["structure"] if n["title"] == "Notes")
    assert notes["nodes"], "Notes spans 39 pages and > 20k tokens, so it must be split"
    spans = [(c["start_index"], c["end_index"]) for c in notes["nodes"]]
    assert spans[0][0] == 2 and spans[-1][1] == 40
    assert all(e - s + 1 <= config.LEAF_SPLIT_PAGES for s, e in spans)
    # items inside the split leaf now map to the window node for their page
    child_ids = {c["node_id"] for c in notes["nodes"]}
    page20_ref = next(
        it.self_ref for it, _ in doc.iterate_items()
        if (prov := getattr(it, "prov", None)) and prov[0].page_no == 20
    )
    assert r["item_node"][page20_ref] in child_ids


def test_no_headings_falls_back_to_page_windows():
    doc = DoclingDocument(name="flat")
    for p in range(1, 31):
        doc.add_page(page_no=p, size=Size(width=600, height=800))
        doc.add_text(label=DocItemLabel.PARAGRAPH, text=f"page {p} body", prov=_prov(p))
    r = docling_to_pageindex(doc)
    assert r["quality"]["fallback"] == "page_windows"
    covered = sorted({p for n in r["structure"] for p in range(n["start_index"], n["end_index"] + 1)})
    assert covered == list(range(1, 31))


# ---------- real filings (skipped until parsed) ----------
REAL = ["AMD_2022_10K", "BOEING_2022_10K"]


def load_parsed(doc_id):
    """The filing's parsed JSON from object storage; skips the test when storage is down or it is not parsed."""
    from rag.storage import parsed_key, store
    try:
        present = store().exists(parsed_key(doc_id))
    except Exception as e:  # MinIO not running
        pytest.skip(f"object storage unavailable ({type(e).__name__})")
    if not present:
        pytest.skip(f"{doc_id} not parsed yet")
    with store().local_copy(parsed_key(doc_id)) as path:
        return DoclingDocument.load_from_json(path)


@pytest.mark.data
@pytest.mark.parametrize("doc_id", REAL)
def test_real_filing(doc_id):
    from ingest.chunk_embed import chunk_document

    doc = load_parsed(doc_id)
    r = docling_to_pageindex(doc)
    n_pages = doc.num_pages()
    nodes = [n for _, n in walk_nodes(r["structure"])]
    assert len(nodes) >= 10
    for n in nodes:
        assert 1 <= n["start_index"] <= n["end_index"] <= n_pages
    assert len(r["pages"]) == n_pages
    assert sum('<block id="' in p["markdown"] for p in r["pages"]) >= 0.9 * n_pages
    # every chunk is linked to a tree section
    node_ids = {n["node_id"] for n in nodes}
    chunks = chunk_document(doc, r["item_node"])
    assert chunks and all(c["node_id"] in node_ids for c in chunks)
    assert all(c["pages"] and min(c["pages"]) >= 1 for c in chunks)


@pytest.mark.data
def test_financebench_page_offset():
    """FinanceBench evidence_page_num is 0-based; Docling pages are 1-based."""
    doc = load_parsed("AMD_2022_10K")
    r = docling_to_pageindex(doc)
    text = {p["page_index"]: re.sub(r"\W+", "", re.sub(r"<[^>]+>", "", p["markdown"])).lower() for p in r["pages"]}
    from rag.storage import financebench_rows
    try:
        qs = financebench_rows()
    except Exception as e:  # MinIO down or the file not moved into storage yet
        pytest.skip(f"FinanceBench file unavailable ({type(e).__name__})")
    hits = misses = 0
    for q in qs:
        for ev in q["evidence"]:
            if ev["doc_name"] != "AMD_2022_10K":
                continue
            probe = re.sub(r"\W+", "", ev["evidence_text"]).lower()[:60]
            on_plus1 = probe in text.get(ev["evidence_page_num"] + 1, "")
            hits += on_plus1
            misses += not on_plus1
    assert hits >= 1 and hits >= misses


def test_flat_sec_items_and_notes_are_nested():
    """Docling sometimes leaves Items, their subsections and Notes as siblings; nest them by numbering."""
    doc = DoclingDocument(name="flat10k")
    for p in range(1, 13):
        doc.add_page(page_no=p, size=Size(width=600, height=800))
    doc.add_heading(text="PART II", level=1, prov=_prov(1))
    seq = [("Item 7. MD&A", 1), ("Overview", 2), ("Liquidity", 3), ("Item 8. Financial Statements", 4),
           ("Consolidated Balance Sheets", 5), ("Note 1 - Basis of Presentation", 6), ("Use of Estimates", 7),
           ("Note 2 - Revenue", 8), ("Disaggregation", 9), ("Item 9. Changes in Accountants", 10)]
    for title, p in seq:
        doc.add_heading(text=title, level=2, prov=_prov(p))
        doc.add_text(label=DocItemLabel.PARAGRAPH, text=f"{title} body", prov=_prov(p))
    doc.add_heading(text="PART III", level=1, prov=_prov(12))
    r = docling_to_pageindex(doc)
    part2 = next(n for n in r["structure"] if n["title"] == "PART II")
    assert [n["title"] for n in part2["nodes"]] == ["Item 7. MD&A", "Item 8. Financial Statements",
                                                   "Item 9. Changes in Accountants"]
    item7, item8, _ = part2["nodes"]
    assert [n["title"] for n in item7["nodes"]] == ["Overview", "Liquidity"]
    assert (item7["start_index"], item7["end_index"]) == (1, 4)
    assert [n["title"] for n in item8["nodes"]] == ["Consolidated Balance Sheets", "Note 1 - Basis of Presentation",
                                                   "Note 2 - Revenue"]
    note1 = item8["nodes"][1]
    assert [n["title"] for n in note1["nodes"]] == ["Use of Estimates"]
    assert item8["end_index"] >= 10
