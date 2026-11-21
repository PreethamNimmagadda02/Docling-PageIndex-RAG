"""PDF upload: document ids, validation, status files, the indexing job, and the API's document endpoints (list, upload,
progress, removal). An uploaded PDF is a document like the evaluation filings; any document except those can be removed.

The tests that need Postgres (`db`) run against the real database of the live stack, which also holds real user
documents. They only create, list and remove documents of their own (the `scratch_docs` fixture, ids `zz_test_...`)
and compare before/after differences, never whole listings."""
import asyncio
import subprocess
import sys
import types
from contextlib import ExitStack, contextmanager
from datetime import datetime

import pypdfium2 as pdfium
import pytest
from fastapi.testclient import TestClient

import config
from ingest import upload as up
from ingest.corpus import CORPUS_IDS
from rag.storage import page_key, parsed_key, pdf_key, status_key, store


def make_pdf(path, pages=1):
    pdf = pdfium.PdfDocument.new()
    for _ in range(pages):
        pdf.new_page(200, 200)
    pdf.save(str(path))
    pdf.close()
    return path.read_bytes()


@pytest.fixture
def temp_store(tmp_path, monkeypatch, local_store):
    """A temporary object store and log folder; MinIO and the real logs are not touched."""
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
    return tmp_path


@pytest.fixture
def sandbox(tmp_path, monkeypatch, temp_store):
    """temp_store, and the removal of a document's index rows is recorded instead of run: no database is written."""
    deleted = []
    monkeypatch.setattr(up, "delete_index", lambda doc_id: deleted.append(doc_id))
    return types.SimpleNamespace(root=tmp_path, deleted=deleted)


# ---- document ids and titles ---------------------------------------------------------------------------------

@pytest.mark.parametrize("title,doc_id", [
    ("Bitcoin whitepaper (technical)", "Bitcoin_whitepaper_technical"),
    ("Q3 report", "Q3_report"),
    ("  --Annual   Report!! 2023 ", "Annual_Report_2023"),
    ("a/b\\c.d", "a_b_c_d"),
    ("Résumé de Zoë", "Resume_de_Zoe"),
    ("Ünïcode – dash", "Unicode_dash"),
    ("x" * 200, "x" * 80),
    ("日本語のレポート", "document"),
    ("", "document"),
    ("(((", "document"),
])
def test_new_doc_id_is_an_ascii_slug_of_the_title(local_store, title, doc_id):
    assert up.new_doc_id(title) == doc_id


@pytest.mark.parametrize("title,doc_id", [
    ("AMD 2022 10K", "AMD_2022_10K_2"),
    ("amd 2022 10k", "amd_2022_10k_2"),
    ("PFIZER 2023Q2 10Q", "PFIZER_2023Q2_10Q_2"),
    ("WALMART_2020_10K", "WALMART_2020_10K_2"),
], ids=["same", "lower-case", "case-differs-from-filing", "already-a-slug"])
def test_a_title_that_slugs_to_a_filing_id_gets_a_number(local_store, title, doc_id):
    assert up.new_doc_id(title) == doc_id


def test_new_doc_id_counts_up_past_taken_ids_ignoring_case(local_store):
    first = up.new_doc_id("Annual report")
    assert first == "Annual_report"
    up.write_status(first, stage="queued")
    assert up.new_doc_id("Annual report") == "Annual_report_2"
    assert up.new_doc_id("annual REPORT") == "annual_REPORT_2"                  # a local disk may not tell the two apart
    up.write_status("Annual_report_2", stage="failed")                           # a failed upload keeps its status object
    up.write_status("Annual_report_3", stage="ready")
    assert up.new_doc_id("Annual report") == "Annual_report_4"
    store().delete(status_key("Annual_report_2"))
    assert up.new_doc_id("Annual report") == "Annual_report_2"                  # the first free number, once an id is freed
    for doc in ("Annual_report", "Annual_report_3"):
        store().delete(status_key(doc))
    assert up.new_doc_id("Annual report") == "Annual_report"                    # a removed document frees its id


def test_upload_titles():
    assert up.clean_title("../../etc/Q3 report.PDF") == "Q3 report"
    assert up.clean_title("C:\\Users\\me\\Annual  Report.pdf") == "Annual Report"
    assert up.clean_title("bad\x00name\x1b[31m.pdf") == "badname[31m"
    assert up.clean_title(".pdf") == "Uploaded PDF" and up.clean_title(None) == "Uploaded PDF"
    assert len(up.clean_title("x" * 500)) == 120


def test_the_upload_id_scheme_and_the_pdf_bank_are_gone():
    assert not hasattr(config, "UPLOAD_PREFIX") and not hasattr(config, "UPLOAD_LIKE")
    for name in ("is_upload_id", "list_ready", "delete_upload"):
        assert not hasattr(up, name)


# ---- validation ----------------------------------------------------------------------------------------------

def test_validate_pdf(tmp_path, monkeypatch):
    ok = tmp_path / "ok.pdf"
    make_pdf(ok, pages=2)
    assert up.validate_pdf(ok) == 2
    monkeypatch.setattr(config, "UPLOAD_MAX_PAGES", 1)
    with pytest.raises(up.UploadError, match="2 pages; the limit is 1"):
        up.validate_pdf(ok)
    monkeypatch.undo()
    fake = tmp_path / "fake.pdf"
    fake.write_bytes(b"PK\x03\x04 this is a zip")
    with pytest.raises(up.UploadError, match="not a PDF"):
        up.validate_pdf(fake)
    damaged = tmp_path / "damaged.pdf"
    damaged.write_bytes(b"%PDF-1.7\nnot really a pdf")
    with pytest.raises(up.UploadError, match="could not be read"):
        up.validate_pdf(damaged)


def test_validate_pdf_password_protected(tmp_path, monkeypatch):
    ok = tmp_path / "ok.pdf"
    make_pdf(ok)

    def locked(_path):
        raise pdfium.PdfiumError("Failed to load document (PDFium: Incorrect password error).")
    monkeypatch.setattr(pdfium, "PdfDocument", locked)
    with pytest.raises(up.UploadError, match="password"):
        up.validate_pdf(ok)


def test_status_file_roundtrip(sandbox):
    assert up.read_status("Annual_report") is None
    up.write_status("Annual_report", stage="queued", title="T")
    up.write_status("Annual_report", stage="parsing", message="m")
    st = up.read_status("Annual_report")
    assert st is not None
    assert (st["stage"], st["title"], st["message"]) == ("parsing", "T", "m") and st["created"] <= st["updated"]
    with pytest.raises(AssertionError):
        up.write_status("Annual_report", stage="bogus")
    assert not list((sandbox.root / "uploads").glob("*.tmp"))


# ---- the indexing job ----------------------------------------------------------------------------------------

def put_pdf(doc, tmp_path):
    store().put_bytes(pdf_key(doc), make_pdf(tmp_path / "x.pdf"))


def queued(title="T"):
    """A new upload whose status is `queued`, as the API leaves it before the job starts."""
    doc = up.new_doc_id(title)
    up.write_status(doc, stage="queued", title=title)
    return doc


def status(doc):
    st = up.read_status(doc)
    assert st is not None
    return st


def run_job_with(monkeypatch, *, text_layer=True, summarize_error=None, ingest_error=None, summarized=None):
    import ingest.parse, ingest.run, ingest.summarize, rag.db
    calls = []
    monkeypatch.setattr(rag.db, "apply_schema", lambda: calls.append("schema"))
    monkeypatch.setattr(ingest.parse, "parse_one", lambda d: calls.append("parse"))
    monkeypatch.setattr(up, "has_text_layer", lambda d: text_layer)

    def fake_ingest(d, title=None):
        if ingest_error:
            raise ingest_error
        calls.append(("ingest", title))
        return {"pages": 7}
    monkeypatch.setattr(ingest.run, "ingest", fake_ingest)

    async def fake_summarize(d, title=None):
        if summarize_error:
            raise summarize_error
        calls.append(("summarize", title))
        return summarized
    monkeypatch.setattr(ingest.summarize, "summarize_doc", fake_summarize)
    return calls


def test_job_success(sandbox, monkeypatch):
    doc = queued("My report")
    assert doc == "My_report"
    put_pdf(doc, sandbox.root)
    calls = run_job_with(monkeypatch)
    up.run_job(doc)
    st = status(doc)
    assert store().exists(pdf_key(doc))                               # a finished upload keeps its PDF
    assert st["stage"] == "ready" and st["pages"] == 7 and st["warning"] is None
    assert calls == ["schema", "parse", ("ingest", "My report"), ("summarize", "My report")]
    assert sandbox.deleted == []


@pytest.mark.parametrize("job_kwargs,warning", [
    ({"summarize_error": RuntimeError("spend cap")}, "summaries were skipped"),
    ({"summarized": {"failed": 3, "nodes": 40}}, "3 of 40 section summaries were skipped"),
], ids=["summarize-raises", "some-sections-failed"])
def test_job_summary_problem_is_a_warning_not_a_failure(sandbox, monkeypatch, job_kwargs, warning):
    doc = queued()
    run_job_with(monkeypatch, **job_kwargs)
    up.run_job(doc)
    st = status(doc)
    assert st["stage"] == "ready" and warning in (st["warning"] or "") and sandbox.deleted == []


@pytest.mark.parametrize("job_kwargs,message_has", [
    ({"text_layer": False}, ["scan", "OCR"]),
    ({"ingest_error": ValueError("boom")}, ["ValueError"]),
], ids=["scanned-pdf", "unexpected-error"])
def test_job_failure_reports_the_reason_and_leaves_nothing_indexed(sandbox, monkeypatch, job_kwargs, message_has):
    doc = queued()
    put_pdf(doc, sandbox.root)
    calls = run_job_with(monkeypatch, **job_kwargs)
    with pytest.raises(SystemExit):
        up.run_job(doc)
    assert not store().exists(pdf_key(doc))                    # a failed upload does not keep its PDF
    st = status(doc)
    assert st["stage"] == "failed" and all(word in st["message"] for word in message_has)
    assert sandbox.deleted == [doc] and ("ingest", "T") not in calls


@pytest.mark.parametrize("args", [[], ["Doc_a", "Doc_b"], ["--bank", "add", "Doc_a"]], ids=["none", "two", "bank"])
def test_the_job_command_takes_exactly_one_doc_id(args):
    """The command line is `python -m ingest.upload <doc_id>`; anything else is refused before any work starts."""
    r = subprocess.run([sys.executable, "-m", "ingest.upload", *args], capture_output=True, text=True, cwd=config.ROOT)
    assert r.returncode == 2 and "usage" in r.stderr


# ---- removing a document, without a database ------------------------------------------------------------------

@pytest.mark.parametrize("doc_id", ["AMD_2022_10K", "NIKE_2023_10K", "WALMART_2020_10K"])
def test_delete_document_refuses_the_evaluation_filings(sandbox, doc_id):
    with pytest.raises(up.UploadError, match="evaluation corpus"):
        up.delete_document(doc_id)
    assert sandbox.deleted == []                                # nothing was touched


def test_delete_document_removes_every_trace_of_one_document(temp_store, monkeypatch):
    import rag.db
    executed = []

    @contextmanager
    def recording_connect():
        yield types.SimpleNamespace(execute=lambda q, params=None: executed.append((q, params)))
    monkeypatch.setattr(rag.db, "connect", recording_connect)
    keep, gone = "Keep_me", "Remove_me"
    for d in (keep, gone):
        stage_objects(d)
    up.delete_document(gone)
    assert [p for _, p in executed] == [(gone,)] * 4 and all(t in q for t, (q, _) in zip(DB_TABLES, executed))   # its index rows
    assert objects_of(gone) == [] and not log_of(gone).exists()
    assert len(objects_of(keep)) == 5 and log_of(keep).exists()  # a neighbour is untouched


DB_TABLES = ("chunks", "blocks", "pages", "documents")


def log_of(doc):
    return config.LOG_DIR / f"upload_{doc}.log"


def stage_objects(doc):
    """Everything a document leaves in storage: PDF, parsed JSON, a page image, its status and the job log."""
    s = store()
    s.put_bytes(pdf_key(doc), b"%PDF-1.4")
    s.put_bytes(parsed_key(doc), b"{}")
    s.put_bytes(page_key(doc, 1), b"png")
    s.put_bytes(page_key(doc, 2), b"png")
    up.write_status(doc, stage="ready", title=doc)
    config.LOG_DIR.mkdir(exist_ok=True)
    log_of(doc).write_text("log")


def objects_of(doc):
    s = store()
    return [k for k in (pdf_key(doc), parsed_key(doc), page_key(doc, 1), page_key(doc, 2), status_key(doc)) if s.exists(k)]


# ---- API -----------------------------------------------------------------------------------------------------

@pytest.fixture
def api(monkeypatch):
    """start(job=None) -> a TestClient on the API whose indexing job is replaced by a stub (the default one marks the
    document ready at once); `started` lists the documents whose job was started."""
    import api.main as main
    stack = ExitStack()

    def start(fake_job=None):
        started = []

        async def default_job(doc_id):
            started.append(doc_id)
            up.write_status(doc_id, stage="ready", message="Ready.")
        monkeypatch.setattr(main, "_run_upload_job", fake_job or default_job)
        monkeypatch.setattr(main, "UPLOAD_JOBS", {})
        c = stack.enter_context(TestClient(main.app))
        setattr(c, "started", started)
        return c
    yield start
    stack.close()


@pytest.fixture
def client(sandbox, api):
    return api()


@pytest.fixture
def live_client(temp_store, api):
    """The API on the real database (a temporary object store, the job stubbed)."""
    return api()


def post(client, data: bytes, name="report.pdf"):
    return client.post("/upload", files={"file": (name, data, "application/pdf")})


def test_upload_accepts_a_pdf_and_reports_status(client, tmp_path):
    data = make_pdf(tmp_path / "x.pdf", pages=3)
    r = post(client, data, "Q3 results.pdf")
    assert r.status_code == 202
    body = r.json()
    assert body["doc_id"] == "Q3_results" and body["title"] == "Q3 results" and body["pages"] == 3
    assert store().get_bytes(pdf_key(body["doc_id"])) == data
    s = client.get(f"/upload/{body['doc_id']}").json()
    assert s["stage"] == "ready" and client.started == [body["doc_id"]]


def test_upload_ids_come_from_the_title_and_never_reuse_a_taken_one(client, tmp_path):
    data = make_pdf(tmp_path / "x.pdf")
    ids = [post(client, data, name).json()["doc_id"] for name in ("Q3 results.pdf", "Q3 results.pdf", "amd 2022 10k.pdf")]
    assert ids == ["Q3_results", "Q3_results_2", "amd_2022_10k_2"]
    assert all(store().exists(pdf_key(d)) for d in ids)
    assert not store().exists(pdf_key("AMD_2022_10K")) and not store().exists(pdf_key("amd_2022_10k"))   # a filing is never overwritten


@pytest.mark.parametrize("data,msg", [(b"hello, not a pdf", "not a PDF"), (b"%PDF-1.4 broken", "could not be read"), (b"", "not a PDF")])
def test_upload_rejects_bad_files_and_keeps_nothing(client, data, msg):
    r = post(client, data)
    assert r.status_code == 400 and msg in r.json()["detail"]
    assert store().list("pdfs/") == [] and client.started == []


def test_upload_refuses_oversize_before_reading_it(client, monkeypatch):
    monkeypatch.setattr(config, "UPLOAD_MAX_MB", 0)   # limit: 64 KB of slack
    r = post(client, b"%PDF-1.4" + b"0" * 300_000)
    assert r.status_code == 413 and "limit" in r.json()["detail"] and client.started == []


def test_upload_refuses_when_too_many_jobs_pending(client, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "UPLOAD_MAX_PENDING", 0)
    r = post(client, make_pdf(tmp_path / "x.pdf"))
    assert r.status_code == 429


def test_status_of_unknown_or_malformed_ids_is_404(client):
    for doc in ("Annual_report", "AMD_2022_10K", "x..%2f..", "nope"):
        assert client.get(f"/upload/{doc}").status_code == 404


def test_orphaned_job_is_reported_failed_not_stuck(client):
    doc = up.new_doc_id("T")
    up.write_status(doc, stage="parsing", title="T", message="Reading")   # no running task, e.g. server restarted
    s = client.get(f"/upload/{doc}").json()
    assert s["stage"] == "failed" and "interrupted" in s["message"]


def test_the_old_listing_and_delete_routes_are_gone(client):
    assert client.get("/uploads").status_code == 404
    assert client.delete("/upload/Annual_report").status_code in (404, 405)


# ---- DELETE /documents/{id} ----------------------------------------------------------------------------------

def test_delete_removes_an_upload(client, sandbox, tmp_path):
    doc = post(client, make_pdf(tmp_path / "x.pdf")).json()["doc_id"]
    assert client.delete(f"/documents/{doc}").status_code == 204
    assert sandbox.deleted == [doc] and not store().exists(pdf_key(doc))
    assert client.get(f"/upload/{doc}").status_code == 404                     # its status is gone too
    assert client.delete(f"/documents/{doc}").status_code == 404               # and it is no longer a document


def test_a_document_that_used_to_be_kept_is_simply_removable(client, tmp_path):
    """The PDF bank is gone: an old `kept` flag in a status object changes nothing."""
    doc = post(client, make_pdf(tmp_path / "x.pdf"), "Banked.pdf").json()["doc_id"]
    up.write_status(doc, kept=True)
    r = client.delete(f"/documents/{doc}")
    assert r.status_code == 204 and not store().exists(pdf_key(doc))


@pytest.mark.parametrize("doc_id", ["AMD_2022_10K", "WALMART_2020_10K"])
def test_delete_refuses_a_filing_and_touches_nothing(client, sandbox, doc_id):
    """The real database is only read (does the document exist?); the index removal and the store are test doubles."""
    store().put_bytes(pdf_key(doc_id), b"%PDF-1.4")                            # in the temporary store, not the real one
    r = client.delete(f"/documents/{doc_id}")
    assert r.status_code == 403 and "evaluation corpus" in r.json()["detail"]
    assert store().exists(pdf_key(doc_id)) and sandbox.deleted == []


@pytest.mark.parametrize("doc_id", ["No_such_document", "bad id", "x%2Fy", "semi;colon", "dollar$"])
def test_delete_of_an_unknown_or_malformed_id_is_404(client, monkeypatch, doc_id):
    removed = []
    monkeypatch.setattr(up, "delete_document", removed.append)
    assert client.delete(f"/documents/{doc_id}").status_code == 404 and removed == []


def test_delete_refused_while_the_job_runs(client, sandbox, monkeypatch):
    import api.main as main
    doc = up.new_doc_id("T")
    up.write_status(doc, stage="parsing", title="T")

    monkeypatch.setitem(main.UPLOAD_JOBS, doc, types.SimpleNamespace(done=lambda: False))
    r = client.delete(f"/documents/{doc}")
    assert r.status_code == 409 and "still being processed" in r.json()["detail"]
    assert sandbox.deleted == [] and up.read_status(doc) is not None


def test_delete_right_after_ready_waits_for_the_job_to_exit(sandbox, api, tmp_path):
    """The job writes `ready` just before its process exits; removing the document in that instant must succeed."""
    async def slow_exit_job(doc_id):
        up.write_status(doc_id, stage="ready", message="Ready.")
        await asyncio.sleep(0.5)
    c = api(slow_exit_job)
    doc = post(c, make_pdf(tmp_path / "x.pdf")).json()["doc_id"]
    assert c.get(f"/upload/{doc}").json()["stage"] == "ready"
    assert c.delete(f"/documents/{doc}").status_code == 204 and c.get(f"/upload/{doc}").status_code == 404


# ---- with Postgres: the listing, the count and a real removal ----------------------------------------------------

def counts(c):
    """(documents counted by /health, the /documents listing), taken while the count holds still."""
    for _ in range(5):
        n = c.get("/health").json()["documents"]
        docs = c.get("/documents").json()
        if c.get("/health").json()["documents"] == n:
            break
    return n, docs


@pytest.mark.db
def test_documents_lists_uploads_newest_first_then_the_filings(live_client, scratch_docs):
    older = scratch_docs.add("Older upload", age=3600)
    newer = scratch_docs.add("Newer upload", pages=4)
    docs = live_client.get("/documents").json()
    by_id = {d["doc_id"]: d for d in docs}
    ids = list(by_id)
    assert ids.index(newer) < ids.index(older)
    added = by_id[newer].pop("added")   # when it was added: the app shows it, and puts it in the address of the page images
    assert datetime.fromisoformat(added) > datetime.fromisoformat(by_id[older]["added"])
    assert by_id[newer] == {"doc_id": newer, "title": "Newer upload", "num_pages": 4, "description": "About Newer upload", "category": None, "removable": True}
    assert by_id[older]["removable"] is True
    assert [d["removable"] for d in docs] == sorted((d["removable"] for d in docs), reverse=True)   # every upload comes before every filing
    assert all(d["removable"] == (d["doc_id"] not in CORPUS_IDS) for d in docs)
    for filing, title in (("AMD_2022_10K", "AMD 2022 10-K"), ("WALMART_2020_10K", None)):
        assert by_id[filing]["removable"] is False and (title is None or by_id[filing]["title"] == title)


@pytest.mark.db
def test_health_counts_every_document_not_only_filings(live_client, scratch_docs):
    before, docs = counts(live_client)
    assert before == len(docs)
    one, two = scratch_docs.add("One"), scratch_docs.add("Two")
    after, docs = counts(live_client)
    assert after == before + 2 == len(docs)
    assert live_client.delete(f"/documents/{one}").status_code == 204
    assert counts(live_client)[0] == before + 1
    assert scratch_docs.rows(two)["documents"] == 1


@pytest.mark.db
def test_delete_removes_the_rows_and_every_stored_object(live_client, scratch_docs):
    keep, gone = scratch_docs.add("Keep me"), scratch_docs.add("Remove me")
    for d in (keep, gone):
        stage_objects(d)
    assert scratch_docs.rows(gone) == {"chunks": 1, "blocks": 1, "pages": 1, "documents": 1}
    r = live_client.delete(f"/documents/{gone}")
    assert r.status_code == 204 and r.content == b""
    assert scratch_docs.rows(gone) == {"chunks": 0, "blocks": 0, "pages": 0, "documents": 0}
    assert objects_of(gone) == [] and not log_of(gone).exists()
    assert gone not in {d["doc_id"] for d in live_client.get("/documents").json()}
    assert scratch_docs.rows(keep) == {"chunks": 1, "blocks": 1, "pages": 1, "documents": 1}   # the other document is untouched
    assert len(objects_of(keep)) == 5 and log_of(keep).exists()


@pytest.mark.db
def test_delete_of_an_indexed_document_without_a_status_object_works(live_client, scratch_docs):
    """A document can exist in the index with no status object (indexed by hand); it is still a document and removable."""
    doc = scratch_docs.add("Indexed by hand")
    assert live_client.delete(f"/documents/{doc}").status_code == 204
    assert scratch_docs.rows(doc)["documents"] == 0


@pytest.mark.db
def test_delete_is_refused_with_409_while_indexing_and_nothing_is_removed(live_client, scratch_docs, monkeypatch):
    import api.main as main
    doc = scratch_docs.add("Being indexed")
    stage_objects(doc)
    up.write_status(doc, stage="parsing", title="Being indexed")
    job = types.SimpleNamespace(done=lambda: False)
    monkeypatch.setitem(main.UPLOAD_JOBS, doc, job)
    assert live_client.delete(f"/documents/{doc}").status_code == 409
    assert scratch_docs.rows(doc)["documents"] == 1 and len(objects_of(doc)) == 5
    job.done = lambda: True                                                   # the job ended
    assert live_client.delete(f"/documents/{doc}").status_code == 204
    assert scratch_docs.rows(doc)["documents"] == 0 and objects_of(doc) == []
