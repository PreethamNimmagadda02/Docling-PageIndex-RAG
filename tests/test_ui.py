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


@pytest.fixture(autouse=True)
def saved_by_the_test(monkeypatch):
    """The UI saves every conversation it answers into the real database, which also holds real conversations: record
    each id saved during a test and delete exactly those afterwards. Yields the list of ids."""
    ids, real_put = [], httpx.put

    def put(url, **kw):
        if "/conversations/" in str(url):
            ids.append(str(url).rsplit("/", 1)[1])
        return real_put(url, **kw)
    monkeypatch.setattr(httpx, "put", put)
    yield ids
    for i in set(ids):
        httpx.delete(f"{API}/conversations/{i}", timeout=10)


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
        if m := re.match(r"(\d+) documents · spent \\\$[\d.]+ of \\\$\d+ cap", c.value):   # \$ so it is not read as maths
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
    # page, footer (differs) -> page again, footer (agrees). The saved-conversation list comes after the footer, so the
    # first run, which the footer cuts short, never asks for it.
    assert calls == {"/health": 4, "/documents": 2, "/conversations": 1}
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


# ---- saved conversations ----------------------------------------------------------------------------------------

def turn(question: str, answer: str = "It was $23.6 billion.") -> list[dict]:
    return [{"role": "user", "content": question}, {"role": "assistant", "content": answer, "rendered": answer}]


def put_conversation(question: str, doc_ids=("AMD_2022_10K",), system="A") -> str:
    """A conversation saved straight through the API (no model call); returns its id."""
    import uuid
    cid = uuid.uuid4().hex
    r = httpx.put(f"{API}/conversations/{cid}", json={"messages": turn(question), "system": system, "doc_ids": list(doc_ids)}, timeout=10)
    assert r.status_code == 200
    return cid


def saved(cid: str) -> dict | None:
    r = httpx.get(f"{API}/conversations/{cid}", timeout=10)
    return r.json() if r.status_code == 200 else None


def conv_rows(at) -> list[str]:
    """Ids of the conversations listed in the sidebar, top to bottom."""
    return [b.key.removeprefix("conv-") for b in at.sidebar.button if (b.key or "").startswith("conv-")]


def is_open(at, cid: str) -> bool:
    """The conversation on screen is marked with a check in its row; the others show a speech bubble."""
    icon = at.sidebar.button(key=f"conv-{cid}").proto.icon
    assert icon in (":material/check_circle:", ":material/chat_bubble:"), icon
    return icon == ":material/check_circle:"


def delete_prompt(at) -> bool:
    return any("Delete this conversation permanently" in w.value for w in at.sidebar.warning)


def test_a_conversation_is_saved_after_each_answer_and_opened_again_after_a_reload(monkeypatch):
    monkeypatch.setenv("RAG_API", API)
    at = fresh_app()
    cid = at.session_state.conv_id
    assert re.fullmatch(r"[0-9a-f]{32}", cid) and saved(cid) is None            # nothing is saved before the first answer
    at.sidebar.radio[0].set_value("A")
    at.sidebar.multiselect[0].set_value(["AMD_2022_10K"])
    at.chat_input[0].set_value("What was AMD's total net revenue in 2022?").run()
    assert not at.exception
    s = saved(cid)
    assert s and len(s["messages"]) == 2 and s["title"] == "What was AMD's total net revenue in 2022?"
    assert s["system"] == "A" and s["doc_ids"] == ["AMD_2022_10K"] and s["messages"][1]["result"]["citations"]
    assert conv_rows(at)[0] == cid                                              # newest first, in the list at once
    at.chat_input[0].set_value("and how did that compare with 2021?").run()
    assert not at.exception and len((saved(cid) or {})["messages"]) == 4 and conv_rows(at).count(cid) == 1   # replaced, not duplicated

    at = fresh_app()                                                            # a browser reload: a new, empty session
    assert at.session_state.messages == [] and at.session_state.conv_id != cid and conv_rows(at)[0] == cid
    at.sidebar.button(key=f"conv-{cid}").click().run()
    assert not at.exception and at.session_state.conv_id == cid and len(at.session_state.messages) == 4
    assert at.session_state.system == "A" and at.session_state.pinned == ["AMD_2022_10K"]   # asked the same way as before
    assert at.sidebar.radio[0].value == "A" and at.sidebar.multiselect[0].value == ["AMD_2022_10K"]
    assert len(at.chat_message) == 4 and is_open(at, cid)   # the open one is marked
    at.chat_input[0].set_value("and in 2020?").run()                            # carries on in the same saved conversation
    assert not at.exception and len((saved(cid) or {})["messages"]) == 6


def test_a_saved_conversation_is_deleted_after_a_confirmation(monkeypatch):
    monkeypatch.setenv("RAG_API", API)
    a, b = put_conversation("Zz delete me first"), put_conversation("Zz keep me")
    at = fresh_app()
    assert {a, b} <= set(conv_rows(at)) and conv_rows(at).index(b) < conv_rows(at).index(a)   # newest first
    at.sidebar.button(key=f"cdel-{a}").click().run()
    assert not at.exception and delete_prompt(at) and saved(a)                  # the first press only asks
    at.sidebar.button(key=f"cdel-no-{a}").click().run()
    assert not delete_prompt(at) and saved(a) and a in conv_rows(at)            # Cancel keeps it
    at.sidebar.button(key=f"cdel-{a}").click().run()
    at.sidebar.button(key=f"cdel-yes-{a}").click().run()
    assert not at.exception and saved(a) is None and a not in conv_rows(at)     # confirmed: this one only
    assert saved(b) and b in conv_rows(at) and not delete_prompt(at)


def test_deleting_the_open_conversation_starts_a_new_one_but_deleting_another_does_not(monkeypatch):
    monkeypatch.setenv("RAG_API", API)
    a, b = put_conversation("Zz open one"), put_conversation("Zz other one")
    at = fresh_app()
    at.sidebar.button(key=f"conv-{a}").click().run()
    assert at.session_state.conv_id == a and len(at.session_state.messages) == 2
    at.sidebar.button(key=f"cdel-{b}").click().run()
    at.sidebar.button(key=f"cdel-yes-{b}").click().run()
    assert saved(b) is None and at.session_state.conv_id == a and len(at.session_state.messages) == 2   # the chat stays
    at.sidebar.button(key=f"cdel-{a}").click().run()
    at.sidebar.button(key=f"cdel-yes-{a}").click().run()
    assert not at.exception and saved(a) is None
    assert at.session_state.messages == [] and at.session_state.conv_id != a and not at.chat_message


def test_new_conversation_keeps_the_old_one_saved(monkeypatch):
    monkeypatch.setenv("RAG_API", API)
    a = put_conversation("Zz stays saved")
    at = fresh_app()
    at.sidebar.button(key=f"conv-{a}").click().run()
    next(b for b in at.sidebar.button if b.label == "New conversation").click().run()
    assert not at.exception and at.session_state.messages == [] and at.session_state.conv_id != a
    assert saved(a) and a in conv_rows(at) and not is_open(at, a)


def test_a_title_is_shown_as_plain_text(monkeypatch):
    monkeypatch.setenv("RAG_API", API)
    a = put_conversation("Is $5 *really* 5_x?")
    at = fresh_app()
    assert at.sidebar.button(key=f"conv-{a}").label == r"Is \$5 \*really\* 5\_x?"   # no maths, bold or italics


def test_opening_drops_documents_that_no_longer_exist_and_a_missing_conversation_says_so(monkeypatch):
    monkeypatch.setenv("RAG_API", API)
    a = put_conversation("Zz old pins", doc_ids=("AMD_2022_10K", "No_such_document"))
    gone = put_conversation("Zz deleted elsewhere")
    at = fresh_app()
    at.sidebar.button(key=f"conv-{a}").click().run()
    assert not at.exception and at.session_state.pinned == ["AMD_2022_10K"]
    assert httpx.delete(f"{API}/conversations/{gone}", timeout=10).status_code == 204   # deleted from another tab
    at.sidebar.button(key=f"conv-{gone}").click().run()
    assert not at.exception and any("could not be opened" in w.value for w in at.sidebar.warning)
    assert at.session_state.conv_id == a and len(at.session_state.messages) == 2        # the chat on screen is untouched
    at.run()
    assert gone not in conv_rows(at)                                                   # and the list has caught up


def test_a_failed_save_is_reported_and_the_chat_stays(monkeypatch):
    monkeypatch.setenv("RAG_API", API)
    at = fresh_app()
    cid = at.session_state.conv_id

    def refuse(url, **kw):
        raise httpx.ConnectError("server gone")
    monkeypatch.setattr(httpx, "put", refuse)
    at.sidebar.radio[0].set_value("A")
    at.sidebar.multiselect[0].set_value(["AMD_2022_10K"])
    at.chat_input[0].set_value("What was AMD's total net revenue in 2022?").run()
    assert not at.exception and len(at.session_state.messages) == 2                    # the answer is on screen
    assert any("could not be saved" in t.value for t in at.toast) and saved(cid) is None
