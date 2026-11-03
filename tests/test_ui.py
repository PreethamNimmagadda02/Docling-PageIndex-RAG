"""Headless UI check (Streamlit AppTest) against a running API. Skipped unless RAG_API is reachable.

The API is the live stack, which also holds real user documents: these tests create documents of their own (an uploaded
PDF, or a `zz_test_` row from the scratch_docs fixture), remove only those, and compare counts before and after.

    RAG_FAKE_LLM=1 CACHE_BACKEND=file CACHE_DIR=$(mktemp -d) uvicorn api.main:app --port 8765 &   then   RAG_API=http://127.0.0.1:8765 pytest tests/test_ui.py
"""
import os
import re
import types
from pathlib import Path

import httpx
import pytest

API = os.environ.get("RAG_API", "http://127.0.0.1:8765")


def _api_up():
    try:
        return httpx.get(f"{API}/health", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _api_up(), reason="API not running")


def test_chat_follow_up_and_citations(monkeypatch):
    monkeypatch.setenv("RAG_API", API)
    at = fresh_app()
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


def test_first_show_page_click_on_a_fresh_answer_keeps_the_citations_open(monkeypatch):
    """The first click used to rerun the page with the answer drawn from history under other widget keys: the
    expander closed and the toggle that was clicked no longer existed, so no page appeared."""
    monkeypatch.setenv("RAG_API", API)
    at = fresh_app()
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


def doc_list() -> list[dict]:
    return httpx.get(f"{API}/documents", timeout=10).json()


def doc_ids() -> set[str]:
    return {d["doc_id"] for d in doc_list()}


def fresh_app():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "ui" / "app.py"), default_timeout=300)
    return at.run()


def caption_count(at) -> int:
    """The N of the sidebar caption 'N documents · spent $X of $Y cap'."""
    for c in at.sidebar.caption:
        if m := re.match(r"(\d+) documents · spent \$[\d.]+ of \$\d+ cap", c.value):
            return int(m.group(1))
    raise AssertionError(f"no count caption in {[c.value for c in at.sidebar.caption]}")


def remove_buttons(at) -> list:
    return [b for b in at.sidebar.button if (b.key or "").startswith("rm-")]


def warned(at) -> bool:
    return any("permanently" in w.value for w in at.sidebar.warning)


def test_one_list_of_every_document_and_filings_cannot_be_removed(monkeypatch):
    monkeypatch.setenv("RAG_API", API)
    at = fresh_app()
    assert not at.exception
    (pick,) = at.sidebar.multiselect
    assert pick.label == "Pin documents (optional)" and pick.value == []
    assert "AMD 2022 10-K" in pick.options and not [o for o in pick.options if o.startswith(("📄", "📚"))]   # plain titles, no icons
    assert not remove_buttons(at)                  # nothing pinned, nothing to remove
    assert at.session_state.doc_count == caption_count(at) and at.session_state.doc_count >= 84
    pick.set_value(["AMD_2022_10K", "WALMART_2020_10K"]).run()
    assert not at.exception
    for doc_id in ("AMD_2022_10K", "WALMART_2020_10K"):
        button = at.sidebar.button(key=f"rm-{doc_id}")
        assert button.disabled and button.label.startswith("🗑 Remove “") and not warned(at)
    assert "AMD 2022 10-K" in at.sidebar.button(key="rm-AMD_2022_10K").label
    assert {"AMD_2022_10K", "WALMART_2020_10K"} <= doc_ids()                               # nothing was removed


def test_the_list_and_the_count_follow_the_server_without_a_reload(monkeypatch, scratch_docs):
    """documents() and health() are asked on every run: a document added or removed elsewhere shows up on the next run,
    and a pinned document that was removed elsewhere drops out of the selection."""
    monkeypatch.setenv("RAG_API", API)
    at = fresh_app()
    before = at.session_state.doc_count
    doc = scratch_docs.add("Zz added from elsewhere")
    at.run()
    assert "Zz added from elsewhere" in at.sidebar.multiselect[0].options
    assert at.session_state.doc_count == before + 1 == caption_count(at)
    at.sidebar.multiselect[0].set_value([doc]).run()
    assert at.session_state.pinned == [doc] and not at.sidebar.button(key=f"rm-{doc}").disabled   # a document of this kind is removable
    assert httpx.delete(f"{API}/documents/{doc}", timeout=30).status_code == 204                   # removed by someone else
    at.run()
    assert not at.exception and at.session_state.pinned == []
    assert "Zz added from elsewhere" not in at.sidebar.multiselect[0].options
    assert at.session_state.doc_count == before == caption_count(at)


def test_the_footer_reruns_the_page_when_the_server_count_differs(monkeypatch):
    """The page remembers how many documents it listed; when /health says otherwise (another tab, an upload that just
    finished) the footer reruns the page so the list catches up."""
    monkeypatch.setenv("RAG_API", API)
    real_get, calls = httpx.get, {"/health": 0, "/documents": 0}

    def get(url, **kw):
        r = real_get(url, **kw)
        path = "/" + str(url).rsplit("/", 1)[1]
        calls[path] = calls.get(path, 0) + 1
        if path == "/health" and calls[path] == 2:       # the footer's first look: one more document than the page listed
            return types.SimpleNamespace(json=lambda: {**r.json(), "documents": r.json()["documents"] + 1})
        return r
    monkeypatch.setattr(httpx, "get", get)
    at = fresh_app()
    assert not at.exception
    assert calls == {"/health": 4, "/documents": 2}      # page, footer (differs) -> page again, footer (agrees)
    assert at.session_state.doc_count == caption_count(at)


def test_upload_a_pdf_pin_ask_and_remove(monkeypatch):
    """Whole flow through the UI: upload -> indexed -> auto-pinned in the one list under its plain title -> offered again
    after a reload -> a question -> removed after a confirmation. With the fake LLM the summaries are canned; parsing,
    indexing and retrieval are real. Other documents on the server are never touched."""
    import streamlit as st

    pdf = text_pdf(["Quarterly Maintenance Report", "The Zanzibar turbine maintenance interval is nine thousand hours.",
                    "Inspections are carried out by the Quokka Field Service team every nine thousand operating hours.",
                    "Spare parts for the Zanzibar turbine are held at the Dar es Salaam depot."])
    picked = types.SimpleNamespace(name="Turbine report (test).pdf", getvalue=lambda: pdf)
    monkeypatch.setenv("RAG_API", API)
    monkeypatch.setattr(st, "file_uploader", lambda *a, **k: picked)
    at = fresh_app()
    assert not at.exception
    count, before = at.session_state.doc_count, doc_ids()
    assert caption_count(at) == count
    doc_id = None
    try:
        next(b for b in at.sidebar.button if b.label == "Upload and index").click().run()
        assert not at.exception
        (doc_id,) = at.session_state.pinned                                   # the new document is pinned at once
        assert re.fullmatch(r"Turbine_report_test(_\d+)?", doc_id) and doc_id not in before and doc_id in doc_ids()
        mine = next(d for d in doc_list() if d["doc_id"] == doc_id)
        assert mine["title"] == "Turbine report (test)" and mine["removable"] is True
        (pick,) = at.sidebar.multiselect
        assert pick.value == [doc_id] and "Turbine report (test)" in pick.options
        assert not [o for o in pick.options if o.startswith(("📄", "📚"))]
        assert pick.options.index("Turbine report (test)") < pick.options.index("AMD 2022 10-K")   # uploads come before the filings
        assert not at.sidebar.caption or all("Turbine" not in c.value for c in at.sidebar.caption)   # no separate list of uploads
        assert at.session_state.doc_count == count + 1 == caption_count(at)   # the count includes the new document

        # a browser reload starts a new session: the document is still in the list, unpinned, and can be selected again
        at = fresh_app()
        assert not at.exception and at.sidebar.multiselect[0].value == [] and "Turbine report (test)" in at.sidebar.multiselect[0].options
        assert not remove_buttons(at)    # nothing selected, nothing to remove
        assert at.session_state.doc_count == count + 1 == caption_count(at)
        at.sidebar.multiselect[0].set_value([doc_id, "AMD_2022_10K"]).run()
        assert not at.exception
        assert not at.sidebar.button(key=f"rm-{doc_id}").disabled and at.sidebar.button(key="rm-AMD_2022_10K").disabled
        assert "Turbine report (test)" in at.sidebar.button(key=f"rm-{doc_id}").label
        at.sidebar.multiselect[0].set_value([doc_id]).run()
        assert not at.exception and at.sidebar.multiselect[0].value == [doc_id]
        at.sidebar.radio[0].set_value("A")
        at.chat_input[0].set_value("How often is the Zanzibar turbine maintained?").run()
        assert not at.exception
        res = at.session_state.messages[1]["result"]
        assert {p[0] for p in res["retrieved_pages"]} == {doc_id}             # searched only the uploaded document

        # removal: the first press only asks, Cancel keeps the document, changing the selection drops the question
        at = fresh_app()
        at.sidebar.multiselect[0].set_value([doc_id]).run()
        at.sidebar.button(key=f"rm-{doc_id}").click().run()
        assert not at.exception and doc_id in doc_ids()
        assert any("permanently" in w.value and "Turbine report (test)" in w.value for w in at.sidebar.warning)
        at.sidebar.button(key=f"rm-no-{doc_id}").click().run()
        assert not at.exception and doc_id in doc_ids() and not warned(at)
        assert not at.sidebar.button(key=f"rm-{doc_id}").disabled and at.session_state.doc_count == count + 1
        at.sidebar.button(key=f"rm-{doc_id}").click().run()
        at.sidebar.multiselect[0].set_value([]).run()
        assert not warned(at)
        at.sidebar.multiselect[0].set_value([doc_id]).run()
        at.sidebar.button(key=f"rm-{doc_id}").click().run()
        at.sidebar.button(key=f"rm-yes-{doc_id}").click().run()               # confirmed: this document only
        assert not at.exception and doc_id not in doc_ids() and at.session_state.pinned == []
        assert "Turbine report (test)" not in at.sidebar.multiselect[0].options
        assert at.session_state.doc_count == count == caption_count(at)       # the count went back down
        assert before <= doc_ids()                                            # every document that was there still is
    finally:
        if doc_id:
            httpx.delete(f"{API}/documents/{doc_id}", timeout=30)             # never leave the test document behind
    if doc_id:
        assert httpx.get(f"{API}/upload/{doc_id}", timeout=10).status_code == 404


def test_failed_upload_shows_the_reason_and_is_discarded(monkeypatch):
    """A PDF with no text layer fails with a clear message and leaves nothing behind on the server."""
    import io

    import pypdfium2 as pdfium
    import streamlit as st

    blank = pdfium.PdfDocument.new()
    blank.new_page(612, 792)
    buf = io.BytesIO()
    blank.save(buf)

    picked = types.SimpleNamespace(name="scan.pdf", getvalue=buf.getvalue)
    deleted, real_delete = [], httpx.delete
    monkeypatch.setenv("RAG_API", API)
    monkeypatch.setattr(st, "file_uploader", lambda *a, **k: picked)
    monkeypatch.setattr(httpx, "delete", lambda url, **k: (deleted.append(str(url)), real_delete(url, **k))[1])
    at = fresh_app()
    before = doc_ids()
    count = httpx.get(f"{API}/health", timeout=10).json()["documents"]
    next(b for b in at.sidebar.button if b.label == "Upload and index").click().run()
    assert not at.exception and doc_ids() - before == set()                # a failed upload is never offered
    assert httpx.get(f"{API}/health", timeout=10).json()["documents"] == count
    assert any("scan" in e.value for e in at.sidebar.error)
    (url,) = deleted                                                        # the UI discards the leftover of its own upload
    assert re.search(r"/documents/scan(_\d+)?$", url)
    assert httpx.get(f"{API}/upload/{url.rsplit('/', 1)[1]}", timeout=10).status_code == 404   # status file removed too
