"""Headless UI check (Streamlit AppTest) against a running API. Skipped unless RAG_API is reachable.

    RAG_FAKE_LLM=1 CACHE_BACKEND=file CACHE_DIR=$(mktemp -d) uvicorn api.main:app --port 8765 &   then   RAG_API=http://127.0.0.1:8765 pytest tests/test_ui.py
"""
import os
import subprocess
import sys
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


@pytest.mark.skipif(not _api_up(), reason="API not running")
def test_first_show_page_click_on_a_fresh_answer_keeps_the_citations_open(monkeypatch):
    """The first click used to rerun the page with the answer drawn from history under other widget keys: the
    expander closed and the toggle that was clicked no longer existed, so no page appeared."""
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("RAG_API", API)
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "ui" / "app.py"), default_timeout=180)
    at.run()
    at.sidebar.radio[0].set_value("A")
    at.sidebar.multiselect[0].set_value(["AMD_2022_10K"])
    at.chat_input[0].set_value("What was AMD's total net revenue in 2022?").run()
    assert not at.exception and at.toggle and not at.get("image")
    keys = [t.key for t in at.toggle]
    at.toggle[0].set_value(True).run()
    assert not at.exception
    assert [t.key for t in at.toggle] == keys  # the same widgets, not new ones under other keys
    assert at.toggle[0].value is True
    assert len(at.get("image")) == 1  # the page is shown on the first click
    at.toggle[0].set_value(False).run()
    assert not at.get("image")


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


def upload_ids() -> list[str]:
    return [u["doc_id"] for u in httpx.get(f"{API}/uploads", timeout=10).json()]


def bank(doc_id: str, action: str) -> None:
    """Put an upload into the PDF bank (or out of it) with the real command, so it acts on the storage the API uses
    (the tests' own storage is a private folder)."""
    r = subprocess.run([sys.executable, "-m", "ingest.upload", "--bank", action, doc_id], capture_output=True, text=True,
                       cwd=Path(__file__).resolve().parent.parent)
    assert r.returncode == 0, r.stderr


def fresh_app():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "ui" / "app.py"), default_timeout=300)
    return at.run()


@pytest.mark.skipif(not _api_up(), reason="API not running")
def test_upload_a_pdf_pin_ask_and_remove(monkeypatch):
    """Whole upload flow through the UI: upload -> indexed -> auto-pinned -> offered again after a reload ->
    re-selected from the dropdown -> a question -> removed. With the fake LLM the summaries are canned; parsing,
    indexing and retrieval are real. Other uploads on the server are never touched."""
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
    before = set(upload_ids())
    assert not at.exception
    next(b for b in at.sidebar.button if b.label == "Upload and index").click().run()
    assert not at.exception
    (doc_id,) = at.session_state.pinned                                   # the new upload is pinned at once
    try:
        assert doc_id.startswith("UPLOAD_") and set(upload_ids()) == before | {doc_id}
        assert "📄 Turbine report (test)" in at.sidebar.multiselect[0].options and at.sidebar.multiselect[0].value == [doc_id]
        assert not at.sidebar.caption or all("Turbine" not in c.value for c in at.sidebar.caption)   # no separate list of uploads
        # a browser reload starts a new session: the upload is still in the dropdown, unpinned, and can be selected again
        at = fresh_app()
        assert not at.exception and at.sidebar.multiselect[0].value == []
        assert "📄 Turbine report (test)" in at.sidebar.multiselect[0].options
        assert not [b for b in at.sidebar.button if b.key == f"rm-{doc_id}"]   # nothing selected, nothing to remove
        at.sidebar.multiselect[0].set_value([doc_id]).run()
        assert not at.exception and at.sidebar.multiselect[0].value == [doc_id]
        at.sidebar.radio[0].set_value("A")
        at.chat_input[0].set_value("How often is the Zanzibar turbine maintained?").run()
        assert not at.exception
        res = at.session_state.messages[1]["result"]
        assert {p[0] for p in res["retrieved_pages"]} == {doc_id}      # searched only the uploaded document
        shared = httpx.get(f"{API}/documents", timeout=10).json()
        assert doc_id not in {d["doc_id"] for d in shared}

        # PDF bank: listed with its own mark, offers no remove button, and the API refuses to delete it
        bank(doc_id, "add")
        at = fresh_app()
        assert "📚 Turbine report (test)" in at.sidebar.multiselect[0].options and "📄 Turbine report (test)" not in at.sidebar.multiselect[0].options
        at.sidebar.multiselect[0].set_value([doc_id]).run()
        assert not at.exception and not [b for b in at.sidebar.button if b.key == f"rm-{doc_id}"]
        assert httpx.delete(f"{API}/upload/{doc_id}", timeout=30).status_code == 403 and doc_id in upload_ids()
        bank(doc_id, "remove")

        # an upload is removed from the list itself: select it, press its remove button
        at = fresh_app()
        at.sidebar.multiselect[0].set_value([doc_id]).run()
        at.sidebar.button(key=f"rm-{doc_id}").click().run()                  # the first press only asks
        assert not at.exception and doc_id in upload_ids()
        assert any("permanently" in w.value and "Turbine report (test)" in w.value for w in at.sidebar.warning)
        at.sidebar.button(key=f"rm-no-{doc_id}").click().run()               # cancel: nothing is removed, the question goes away
        assert not at.exception and doc_id in upload_ids() and not any("permanently" in w.value for w in at.sidebar.warning)
        at.sidebar.button(key=f"rm-{doc_id}").click().run()
        at.sidebar.multiselect[0].set_value([]).run()                        # changing the selection also drops the question
        assert not any("permanently" in w.value for w in at.sidebar.warning)
        at.sidebar.multiselect[0].set_value([doc_id]).run()
        at.sidebar.button(key=f"rm-{doc_id}").click().run()
        at.sidebar.button(key=f"rm-yes-{doc_id}").click().run()              # confirmed: this upload only, never anyone else's
        assert not at.exception and doc_id not in upload_ids() and at.session_state.pinned == []
        assert "📄 Turbine report (test)" not in at.sidebar.multiselect[0].options
    finally:
        subprocess.run([sys.executable, "-m", "ingest.upload", "--bank", "remove", doc_id], capture_output=True,
                       cwd=Path(__file__).resolve().parent.parent)           # never leave a test document in the bank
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
    before = set(upload_ids())
    next(b for b in at.sidebar.button if b.label == "Upload and index").click().run()
    assert not at.exception and set(upload_ids()) == before                # a failed upload is never offered
    assert any("scan" in e.value for e in at.sidebar.error)
    (url,) = deleted
    assert httpx.get(url.replace("/upload/", "/upload/"), timeout=10).status_code == 404   # status file removed too
