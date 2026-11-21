"""Reading a document in the app: its section outline, the search inside it, and the small page images. On the real
database (scratch documents only) and a temporary object store; no model is called."""
import io

import pytest
from psycopg.types.json import Jsonb

import api.main as main
from rag.db import connect
from rag.storage import page_key

TREE = [
    {"title": "Front matter", "node_id": "front", "start_index": 1, "end_index": 1, "nodes": []},
    {"title": "1 Admission", "node_id": "0001", "start_index": 2, "end_index": 5, "summary": "Who may apply.\n" + "A long summary. " * 40,
     "nodes": [{"title": "1.1 Fees", "node_id": "0002", "start_index": 3, "end_index": 4, "summary": "What is paid, and when.", "nodes": []},
               {"title": "", "node_id": "0003", "start_index": 5, "end_index": 5}]},
]
PAGES = {
    1: '<block id="#/texts/0">The notice period is\nthirty days.</block>\n<block id="#/texts/1">Nothing of the kind here.</block>',
    2: '<block id="#/tables/0">| Item | Notice |\n|---|---|\n| Period | 30 days (see 4.2) |</block>',
    3: "A page stored without any tags still gives notice.",
}


def fill(doc_id: str) -> None:
    """Give a scratch document a section tree, three pages of text and a box for the table on page 2."""
    with connect() as conn:
        conn.execute("UPDATE documents SET tree = %s, num_pages = 3 WHERE doc_id = %s", (Jsonb(TREE), doc_id))
        conn.execute("DELETE FROM pages WHERE doc_id = %s", (doc_id,))
        for page_no, markdown in PAGES.items():
            conn.execute("INSERT INTO pages (doc_id, page_no, markdown) VALUES (%s, %s, %s)", (doc_id, page_no, markdown))
        conn.execute("INSERT INTO blocks (doc_id, ref, page_no, bbox) VALUES (%s, '#/tables/0', 2, %s)", (doc_id, [0.1, 0.2, 0.9, 0.5]))


# ---------------------------------------------------------------- outline
@pytest.mark.db
def test_the_outline_is_the_section_tree_with_short_summaries(client, scratch_docs):
    doc = scratch_docs.add("Rules of admission")
    fill(doc)
    r = client.get(f"/documents/{doc}/outline")
    assert r.status_code == 200 and r.headers["content-encoding"] == "gzip"   # a long manual has thousands of sections
    out = r.json()
    assert (out["doc_id"], out["title"], out["num_pages"]) == (doc, "Rules of admission", 3)
    front, admission = out["sections"]
    assert front == {"id": "front", "title": "Front matter", "page": 1, "end": 1, "summary": "", "nodes": []}
    assert (admission["title"], admission["page"], admission["end"]) == ("1 Admission", 2, 5)
    assert admission["summary"].startswith("Who may apply. A long summary.") and admission["summary"].endswith("…")   # one line, cut at a word
    assert len(admission["summary"]) <= main.OUTLINE_SUMMARY_CHARS + 1
    fees, untitled = admission["nodes"]
    assert (fees["title"], fees["page"], fees["summary"], fees["nodes"]) == ("1.1 Fees", 3, "What is paid, and when.", [])
    assert untitled["title"] == "Untitled section" and untitled["nodes"] == []


@pytest.mark.db
def test_the_outline_of_a_document_without_sections_is_empty(client, scratch_docs):
    doc = scratch_docs.add("One page")
    assert client.get(f"/documents/{doc}/outline").json()["sections"] == []
    assert client.get(f"/documents/{doc}/outline", headers={"Accept-Encoding": "identity"}).json()["sections"] == []   # and uncompressed, when asked


@pytest.mark.db
@pytest.mark.parametrize("path", ["outline", "search?q=notice"])
def test_reading_an_unknown_document_is_a_404(client, path):
    assert client.get(f"/documents/no_such_document_zz/{path}").status_code == 404
    assert client.get(f"/documents/..%2Fetc/{path}").status_code == 404


# ---------------------------------------------------------------- find in a document
@pytest.mark.db
def test_find_lists_the_passages_with_their_page_and_place(client, scratch_docs):
    doc = scratch_docs.add("Rules of notice")
    fill(doc)
    found = client.get(f"/documents/{doc}/search", params={"q": "NOTICE"}).json()
    assert (found["query"], found["total"], found["pages"]) == ("NOTICE", 3, 3)
    first, table, plain = found["hits"]   # in reading order
    assert (first["page"], first["block"], first["matches"]) == (1, "#/texts/0", 1)
    assert first["bbox"] == pytest.approx([0.0, 0.0, 1.0, 1.0]) and first["snippet"] == "The notice period is thirty days."
    assert (table["page"], table["block"]) == (2, "#/tables/0") and table["bbox"] == pytest.approx([0.1, 0.2, 0.9, 0.5])
    assert table["snippet"] == "Item Notice Period 30 days (see 4.2)"   # a table's text, without its pipes and rules
    assert (plain["page"], plain["block"], plain["bbox"]) == (3, None, None)   # a page without block tags is one passage


@pytest.mark.db
def test_find_matches_exact_words_across_a_line_break_and_never_the_markup(client, scratch_docs):
    doc = scratch_docs.add("Rules of notice")
    fill(doc)
    find = lambda q: client.get(f"/documents/{doc}/search", params={"q": q}).json()
    assert [h["block"] for h in find("is  thirty")["hits"]] == ["#/texts/0"]   # "is\nthirty" in the page text
    assert find("thirty notice")["total"] == 0        # the words in this order, not just both of them
    assert [h["page"] for h in find("Period 30 days")["hits"]] == [2]   # across a table's cells, as the passage reads
    assert find("block")["total"] == 0 and find("texts")["total"] == 0   # the tags around a passage are not its text
    assert [h["page"] for h in find("(see 4.2)")["hits"]] == [2]      # typed characters are literal,
    assert find("[a-z]+ (days")["total"] == 0 and find("4.2")["total"] == 1   # never a pattern
    assert find("zebra")["hits"] == []


@pytest.mark.db
def test_find_lists_a_limited_number_of_passages_but_counts_them_all(client, scratch_docs, monkeypatch):
    doc = scratch_docs.add("Rules of notice")
    fill(doc)
    monkeypatch.setattr(main, "FIND_MAX_HITS", 2)
    found = client.get(f"/documents/{doc}/search", params={"q": "notice"}).json()
    assert len(found["hits"]) == 2 and found["total"] == 3 and found["pages"] == 3


@pytest.mark.db
@pytest.mark.parametrize("q", ["a", " ", "x" * 81])
def test_find_needs_two_to_eighty_characters(client, scratch_docs, q):
    doc = scratch_docs.add("Rules of notice")
    assert client.get(f"/documents/{doc}/search", params={"q": q}).status_code == 422


def test_a_long_passage_is_shown_around_its_first_match():
    assert main._clip("one two  three\nfour", 9) == "one two…" and main._clip("short", 9) == "short" and main._clip(None, 9) == ""
    assert main._passage("| a | b |\n|---|---|\n| c |  d |") == "a b c d"


# ---------------------------------------------------------------- page images: small ones, and when the browser may keep them
@pytest.fixture
def page_png(local_store):
    """A stored page image, 850 by 1100; returns its document id."""
    from PIL import Image

    main._thumbnail.cache_clear()
    buf = io.BytesIO()
    Image.new("RGB", (850, 1100), "white").save(buf, format="PNG")
    local_store.put_bytes(page_key("zz_test_pages", 1), buf.getvalue())
    yield "zz_test_pages"
    main._thumbnail.cache_clear()


def test_a_page_image_can_be_asked_for_small(client, page_png):
    from PIL import Image

    whole = client.get(f"/page/{page_png}/1")
    assert whole.status_code == 200 and whole.headers["content-type"] == "image/png" and "cache-control" not in whole.headers
    for asked, width in ((1, 120), (100, 120), (121, 240), (480, 480), (4000, 480)):   # the nearest size that is at least as wide
        small = client.get(f"/page/{page_png}/1", params={"w": asked})
        assert small.status_code == 200 and small.headers["content-type"] == "image/jpeg"
        img = Image.open(io.BytesIO(small.content))
        assert img.size[0] == width and img.size[1] == pytest.approx(width * 1100 / 850, abs=1)   # the page keeps its shape
    assert len(client.get(f"/page/{page_png}/1", params={"w": 120}).content) < len(whole.content)
    assert client.get(f"/page/{page_png}/2", params={"w": 120}).status_code == 404
    assert client.get(f"/page/{page_png}/1", params={"w": 0}).status_code == 422


def test_a_page_address_with_a_version_is_kept_by_the_browser(client, page_png):
    for params in ({"v": "1763000000"}, {"v": "1763000000", "w": 120}):
        assert "immutable" in client.get(f"/page/{page_png}/1", params=params).headers["cache-control"]
    assert "cache-control" not in client.get(f"/page/{page_png}/1", params={"w": 120}).headers   # no version: asked for again each time
