"""Document categories: the library's own grouping, set with PATCH /documents/{id} and listed by GET /documents. Tests
use their own scratch documents; the one test that touches a filing puts its category back afterwards."""
import numpy as np
import pytest

from ingest.corpus import CORPUS_IDS


def category_of(client, doc_id):
    return next(d for d in client.get("/documents").json() if d["doc_id"] == doc_id)["category"]


def test_a_category_is_set_changed_and_cleared(client, scratch_docs):
    d = scratch_docs.add("Lease agreement")
    r = client.patch(f"/documents/{d}", json={"category": "  Contracts   and\nleases "})
    assert r.status_code == 200 and r.json() == {"doc_id": d, "category": "Contracts and leases"}
    assert category_of(client, d) == "Contracts and leases"
    assert client.patch(f"/documents/{d}", json={"category": "Legal"}).json()["category"] == "Legal"
    for empty in ("", "   ", None):
        client.patch(f"/documents/{d}", json={"category": "Legal"})
        assert client.patch(f"/documents/{d}", json={"category": empty}).json()["category"] is None
        assert category_of(client, d) is None


@pytest.mark.parametrize("body", [{}, {"category": "x" * 41}, {"category": 5}])
def test_a_bad_body_changes_nothing(client, scratch_docs, body):
    d = scratch_docs.add("Lease agreement")
    assert client.patch(f"/documents/{d}", json=body).status_code == 422
    assert category_of(client, d) is None


@pytest.mark.parametrize("doc_id", ["zz_test_no_such_document", "../etc", "a b"])
def test_an_unknown_document_is_a_404(client, doc_id):
    assert client.patch(f"/documents/{doc_id}", json={"category": "Legal"}).status_code == 404


def test_a_filing_can_be_categorised_too(client):
    d = CORPUS_IDS[0]
    before = category_of(client, d)
    try:
        assert client.patch(f"/documents/{d}", json={"category": "Annual reports"}).status_code == 200
        assert category_of(client, d) == "Annual reports"
    finally:
        client.patch(f"/documents/{d}", json={"category": before})


def test_reindexing_a_document_keeps_its_category(client, scratch_docs):
    from ingest.load import load_document
    d = scratch_docs.add("Lease agreement")
    client.patch(f"/documents/{d}", json={"category": "Contracts"})
    load_document(d, {"structure": [], "pages": [{"page_index": 1, "markdown": "x"}], "blocks": []}, [],
                  np.zeros((0, 384), dtype=np.float32), 1, title="Lease agreement")
    assert category_of(client, d) == "Contracts"
