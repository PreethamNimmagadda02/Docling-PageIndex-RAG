"""Headless UI check (Streamlit AppTest) against a running API. Skipped unless RAG_API is reachable.

    RAG_FAKE_LLM=1 CACHE_BACKEND=file CACHE_DIR=$(mktemp -d) uvicorn api.main:app --port 8765 &   then   RAG_API=http://127.0.0.1:8765 pytest tests/test_ui.py
"""
import os
from pathlib import Path

import httpx
import pytest

API = os.environ.get("RAG_API", "http://127.0.0.1:8765")


def _api_up():
    try:
        return httpx.get(f"{API}/health", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


@pytest.mark.skipif(not _api_up(), reason="API not running")
def test_chat_follow_up_and_citations(monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("RAG_API", API)
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "ui" / "app.py"), default_timeout=180)
    at.run()
    assert not at.exception
    at.sidebar.radio[0].set_value("A")
    at.sidebar.multiselect[0].set_value(["AMD_2022_10K"])
    at.chat_input[0].set_value("What was AMD's total net revenue in 2022?").run()
    assert not at.exception
    assert len(at.session_state.messages) == 2
    first = at.session_state.messages[1]["result"]
    assert first["citations"] and first["citations"][0]["in_context"]
    assert "[1]" in at.session_state.messages[1]["rendered"]
    at.chat_input[0].set_value("and how did that compare with 2021?").run()
    assert not at.exception
    second = at.session_state.messages[3]["result"]
    assert second["standalone_question"] and second["standalone_question"] != "and how did that compare with 2021?"
    # the citation's page image (with highlight) is served
    c = second["citations"][0]
    r = httpx.get(f"{API}/page/{c['doc_id']}/{c['page']}", params={"refs": [c["block"]]}, timeout=30)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"


def text_pdf(paragraphs: list[str]) -> bytes:
    """A tiny valid one-page PDF with a text layer (no external files)."""
    lines = [ln for para in paragraphs for ln in (para, "")]
    stream = "BT /F1 11 Tf 56 760 Td 15 TL " + " ".join(f"({ln}) Tj T*" for ln in lines) + " ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 5 0 R /Resources << /Font << /F1 4 0 R >> >> >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream"]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    return out + f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


@pytest.mark.skipif(not _api_up(), reason="API not running")
def test_upload_a_pdf_pin_ask_and_remove(monkeypatch):
    """Whole upload flow through the UI: upload -> indexed -> auto-pinned -> a question -> removed. With the fake
    LLM the summaries are canned; parsing, indexing and retrieval are real."""
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    pdf = text_pdf(["Quarterly Maintenance Report", "The Zanzibar turbine maintenance interval is nine thousand hours.",
                    "Inspections are carried out by the Quokka Field Service team every nine thousand operating hours.",
                    "Spare parts for the Zanzibar turbine are held at the Dar es Salaam depot."])

    class Picked:
        name = "Turbine report (test).pdf"

        def getvalue(self):
            return pdf
    monkeypatch.setenv("RAG_API", API)
    monkeypatch.setattr(st, "file_uploader", lambda *a, **k: Picked())
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "ui" / "app.py"), default_timeout=300)
    at.run()
    assert not at.exception and not at.session_state.uploads
    next(b for b in at.sidebar.button if b.label == "Upload and index").click().run()
    assert not at.exception
    (doc_id, info), = at.session_state.uploads.items()
    try:
        assert doc_id.startswith("UPLOAD_") and info["title"] == "Turbine report (test)"
        assert at.session_state.pinned == [doc_id] and at.query_params["up"] == doc_id
        assert "Turbine report (test)" in at.sidebar.multiselect[0].options and at.sidebar.multiselect[0].value == [doc_id]
        at.sidebar.radio[0].set_value("A")
        at.chat_input[0].set_value("How often is the Zanzibar turbine maintained?").run()
        assert not at.exception
        res = at.session_state.messages[1]["result"]
        assert {p[0] for p in res["retrieved_pages"]} == {doc_id}      # searched only the uploaded document
        shared = httpx.get(f"{API}/documents", timeout=10).json()
        assert doc_id not in {d["doc_id"] for d in shared}
        next(b for b in at.sidebar.button if b.label == "✕").click().run()   # the UI's own remove button
        assert not at.exception and not at.session_state.uploads and at.session_state.pinned == []
    finally:
        httpx.delete(f"{API}/upload/{doc_id}", timeout=30)
    assert httpx.get(f"{API}/upload/{doc_id}", timeout=10).status_code == 404


@pytest.mark.skipif(not _api_up(), reason="API not running")
def test_failed_upload_shows_the_reason_and_is_discarded(monkeypatch):
    """A PDF with no text layer fails with a clear message and leaves nothing behind on the server."""
    import pypdfium2 as pdfium
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    blank = pdfium.PdfDocument.new()
    blank.new_page(612, 792)
    import io
    buf = io.BytesIO()
    blank.save(buf)

    class Picked:
        name = "scan.pdf"

        def getvalue(self):
            return buf.getvalue()
    deleted, real_delete = [], httpx.delete
    monkeypatch.setenv("RAG_API", API)
    monkeypatch.setattr(st, "file_uploader", lambda *a, **k: Picked())
    monkeypatch.setattr(httpx, "delete", lambda url, **k: (deleted.append(str(url)), real_delete(url, **k))[1])
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "ui" / "app.py"), default_timeout=300)
    at.run()
    next(b for b in at.sidebar.button if b.label == "Upload and index").click().run()
    assert not at.exception and not at.session_state.uploads
    assert any("scan" in e.value for e in at.sidebar.error)
    (url,) = deleted
    assert httpx.get(url.replace("/upload/", "/upload/"), timeout=10).status_code == 404   # status file removed too
