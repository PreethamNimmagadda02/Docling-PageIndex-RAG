"""PDF upload: validation, status files, the indexing job, the API endpoints, and isolation from the shared corpus."""
import asyncio
import tempfile
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from fastapi.testclient import TestClient

import config
from ingest import upload as up
from rag.storage import pdf_key, status_key, store


def make_pdf(path, pages=1):
    pdf = pdfium.PdfDocument.new()
    for _ in range(pages):
        pdf.new_page(200, 200)
    pdf.save(str(path))
    pdf.close()
    return path.read_bytes()


@pytest.fixture
def sandbox(tmp_path, monkeypatch, local_store):
    """Uploads go to a temporary local store and log folder; no database, MinIO or model is touched."""
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
    deleted = []
    monkeypatch.setattr(up, "delete_index", lambda doc_id: deleted.append(doc_id))
    return tmp_path, deleted


# ---- validation ----------------------------------------------------------------------------------------------

def test_upload_ids_and_titles():
    assert up.is_upload_id(up.new_doc_id())
    for bad in ("AMD_2022_10K", "UPLOAD_", "UPLOAD_XYZ", "UPLOAD_ab12cd34ef56/../x", "upload_ab12cd34ef56", "UPLOAD_ab12cd34ef567"):
        assert not up.is_upload_id(bad)
    assert up.clean_title("../../etc/Q3 report.PDF") == "Q3 report"
    assert up.clean_title("C:\\Users\\me\\Annual  Report.pdf") == "Annual Report"
    assert up.clean_title("bad\x00name\x1b[31m.pdf") == "badname[31m"
    assert up.clean_title(".pdf") == "Uploaded PDF" and up.clean_title(None) == "Uploaded PDF"
    assert len(up.clean_title("x" * 500)) == 120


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
    assert up.read_status("UPLOAD_ab12cd34ef56") is None
    up.write_status("UPLOAD_ab12cd34ef56", stage="queued", title="T")
    up.write_status("UPLOAD_ab12cd34ef56", stage="parsing", message="m")
    st = up.read_status("UPLOAD_ab12cd34ef56")
    assert st is not None
    assert (st["stage"], st["title"], st["message"]) == ("parsing", "T", "m") and st["created"] <= st["updated"]
    with pytest.raises(AssertionError):
        up.write_status("UPLOAD_ab12cd34ef56", stage="bogus")
    assert not list((sandbox[0] / "uploads").glob("*.tmp"))


# ---- the indexing job ----------------------------------------------------------------------------------------

def put_pdf(doc):
    """Put a PDF into the store; returns its key."""
    from rag.storage import pdf_key, store
    tmp = Path(tempfile.mkdtemp()) / "x.pdf"
    make_pdf(tmp)
    store().put_file(pdf_key(doc), tmp)
    return pdf_key(doc)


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
    doc = up.new_doc_id()
    up.write_status(doc, stage="queued", title="My report")
    keep = put_pdf(doc)
    calls = run_job_with(monkeypatch)
    up.run_job(doc)
    st = up.read_status(doc)
    assert st is not None
    assert store().exists(keep)                                       # a finished upload keeps its PDF
    assert st["stage"] == "ready" and st["pages"] == 7 and st["warning"] is None
    assert calls == ["schema", "parse", ("ingest", "My report"), ("summarize", "My report")]
    assert sandbox[1] == []


def test_job_summary_failure_is_a_warning_not_a_failure(sandbox, monkeypatch):
    doc = up.new_doc_id()
    up.write_status(doc, stage="queued", title="T")
    run_job_with(monkeypatch, summarize_error=RuntimeError("spend cap"))
    up.run_job(doc)
    st = up.read_status(doc)
    assert st is not None
    assert st["stage"] == "ready" and "summaries were skipped" in (st["warning"] or "") and sandbox[1] == []


def test_job_reports_how_many_summaries_were_skipped(sandbox, monkeypatch):
    doc = up.new_doc_id()
    up.write_status(doc, stage="queued", title="T")
    run_job_with(monkeypatch, summarized={"failed": 3, "nodes": 40})
    up.run_job(doc)
    st = up.read_status(doc)
    assert st is not None
    assert st["stage"] == "ready" and "3 of 40 section summaries were skipped" in (st["warning"] or "")


def test_job_scanned_pdf_fails_with_a_clear_message_and_leaves_nothing_indexed(sandbox, monkeypatch):
    doc = up.new_doc_id()
    up.write_status(doc, stage="queued", title="T")
    gone = put_pdf(doc)
    calls = run_job_with(monkeypatch, text_layer=False)
    with pytest.raises(SystemExit):
        up.run_job(doc)
    assert not store().exists(gone)                            # a failed upload does not keep its PDF
    st = up.read_status(doc)
    assert st is not None
    assert st["stage"] == "failed" and "scan" in st["message"] and "OCR" in st["message"]
    assert sandbox[1] == [doc] and ("ingest", "T") not in calls


def test_job_unexpected_error_fails_and_cleans_up(sandbox, monkeypatch):
    doc = up.new_doc_id()
    up.write_status(doc, stage="queued", title="T")
    gone = put_pdf(doc)
    run_job_with(monkeypatch, ingest_error=ValueError("boom"))
    with pytest.raises(SystemExit):
        up.run_job(doc)
    st = up.read_status(doc)
    assert not store().exists(gone) and st is not None and st["stage"] == "failed"
    assert "ValueError" in st["message"] and sandbox[1] == [doc]


# ---- API -----------------------------------------------------------------------------------------------------

@pytest.fixture
def client(sandbox, monkeypatch):
    import api.main as main

    started = []

    async def fake_job(doc_id):
        started.append(doc_id)
        up.write_status(doc_id, stage="ready", message="Ready.")
    monkeypatch.setattr(main, "_run_upload_job", fake_job)
    monkeypatch.setattr(main, "UPLOAD_JOBS", {})
    with TestClient(main.app) as c:
        setattr(c, "started", started)
        setattr(c, "dirs", sandbox[0])
        yield c


def post(client, data: bytes, name="report.pdf"):
    return client.post("/upload", files={"file": (name, data, "application/pdf")})


def test_upload_accepts_a_pdf_and_reports_status(client, tmp_path):
    data = make_pdf(tmp_path / "x.pdf", pages=3)
    r = post(client, data, "Q3 results.pdf")
    assert r.status_code == 202
    body = r.json()
    assert up.is_upload_id(body["doc_id"]) and body["title"] == "Q3 results" and body["pages"] == 3
    assert store().get_bytes(pdf_key(body["doc_id"])) == data
    s = client.get(f"/upload/{body['doc_id']}").json()
    assert s["stage"] == "ready" and client.started == [body["doc_id"]]


@pytest.mark.parametrize("data,msg", [(b"hello, not a pdf", "not a PDF"), (b"%PDF-1.4 broken", "could not be read"), (b"", "not a PDF")])
def test_upload_rejects_bad_files_and_keeps_nothing(client, data, msg):
    r = post(client, data)
    assert r.status_code == 400 and msg in r.json()["detail"]
    assert store().list("pdfs/") == [] and client.started == []


def test_upload_refuses_oversize_before_reading_it(client, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "UPLOAD_MAX_MB", 0)   # limit: 64 KB of slack
    r = post(client, b"%PDF-1.4" + b"0" * 300_000)
    assert r.status_code == 413 and "limit" in r.json()["detail"] and client.started == []


def test_upload_refuses_when_too_many_jobs_pending(client, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "UPLOAD_MAX_PENDING", 0)
    r = post(client, make_pdf(tmp_path / "x.pdf"))
    assert r.status_code == 429


def test_uploads_lists_finished_ones_newest_first(client, tmp_path):
    first = post(client, make_pdf(tmp_path / "a.pdf", pages=2), "First.pdf").json()["doc_id"]
    second = post(client, make_pdf(tmp_path / "b.pdf", pages=3), "Second.pdf").json()["doc_id"]
    up.write_status(up.new_doc_id(), stage="parsing", title="Still running")
    up.write_status(up.new_doc_id(), stage="failed", title="Broken", message="x")
    store().put_bytes(status_key("not-an-upload"), b"{}")                      # a stray object is ignored
    rows = client.get("/uploads").json()
    assert rows == [{"doc_id": second, "title": "Second", "pages": 3, "kept": False},
                    {"doc_id": first, "title": "First", "pages": 2, "kept": False}]
    assert client.delete(f"/upload/{second}").status_code == 204
    assert [r["doc_id"] for r in client.get("/uploads").json()] == [first]      # a removed upload is no longer offered


def test_the_pdf_bank_is_listed_and_cannot_be_removed(client, tmp_path):
    mine = post(client, make_pdf(tmp_path / "a.pdf"), "Mine.pdf").json()["doc_id"]
    bank = post(client, make_pdf(tmp_path / "b.pdf"), "Banked.pdf").json()["doc_id"]
    up.write_status(bank, kept=True)
    listed = {r["doc_id"]: r["kept"] for r in client.get("/uploads").json()}
    assert listed == {mine: False, bank: True}
    r = client.delete(f"/upload/{bank}")
    assert r.status_code == 403 and "PDF bank" in r.json()["detail"]
    assert store().exists(pdf_key(bank)) and client.get(f"/upload/{bank}").status_code == 200   # nothing was touched
    assert client.delete(f"/upload/{mine}").status_code == 204                                  # ordinary uploads still go
    up.write_status(bank, kept=False)
    assert client.delete(f"/upload/{bank}").status_code == 204                                  # taken out of the bank: removable


def test_bank_command_marks_finished_uploads_only(sandbox, tmp_path):
    import os
    import subprocess
    import sys
    done, running = up.new_doc_id(), up.new_doc_id()
    up.write_status(done, stage="ready", title="Done")
    up.write_status(running, stage="parsing", title="Busy")
    env = {**os.environ, "STORAGE": "local", "LOCAL_STORE_DIR": str(config.LOCAL_STORE_DIR), "CACHE_BACKEND": "file"}
    run = lambda *args: subprocess.run([sys.executable, "-m", "ingest.upload", *args], capture_output=True, text=True, env=env, cwd=config.ROOT)
    assert run("--bank", "add", done).returncode == 0
    st_done = up.read_status(done)
    assert st_done is not None and st_done["kept"] is True
    bad = run("--bank", "add", running)
    st_running = up.read_status(running)
    assert bad.returncode != 0 and "not a finished upload" in bad.stderr and not (st_running and st_running.get("kept"))
    assert run("--bank", "add", "AMD_2022_10K").returncode != 0                                  # corpus filings are not uploads
    assert run("--bank", "remove", done).returncode == 0
    st_done2 = up.read_status(done)
    assert st_done2 is not None and st_done2["kept"] is False


def test_status_of_unknown_or_malformed_ids_is_404(client):
    for doc in ("UPLOAD_ab12cd34ef56", "AMD_2022_10K", "UPLOAD_..%2f..", "nope"):
        assert client.get(f"/upload/{doc}").status_code == 404


def test_orphaned_job_is_reported_failed_not_stuck(client):
    doc = up.new_doc_id()
    up.write_status(doc, stage="parsing", title="T", message="Reading")   # no running task, e.g. server restarted
    s = client.get(f"/upload/{doc}").json()
    assert s["stage"] == "failed" and "interrupted" in s["message"]


def test_delete_removes_an_upload_and_never_a_corpus_document(client, tmp_path):
    doc = post(client, make_pdf(tmp_path / "x.pdf")).json()["doc_id"]
    assert client.delete(f"/upload/{doc}").status_code == 204
    assert not store().exists(pdf_key(doc)) and client.get(f"/upload/{doc}").status_code == 404
    assert client.delete("/upload/AMD_2022_10K").status_code == 404
    assert client.delete("/upload/UPLOAD_ab12cd34ef56").status_code == 404


def test_delete_refused_while_the_job_runs(client, tmp_path, monkeypatch):
    import api.main as main
    doc = up.new_doc_id()
    up.write_status(doc, stage="parsing", title="T")

    class Running:
        def done(self):
            return False
    monkeypatch.setitem(main.UPLOAD_JOBS, doc, Running())
    assert client.delete(f"/upload/{doc}").status_code == 409


def test_delete_right_after_ready_waits_for_the_job_to_exit(client, tmp_path, monkeypatch):
    """The job writes `ready` just before its process exits; removing the document in that instant must succeed."""
    import api.main as main

    async def slow_exit_job(doc_id):
        up.write_status(doc_id, stage="ready", message="Ready.")
        await asyncio.sleep(0.5)
    monkeypatch.setattr(main, "_run_upload_job", slow_exit_job)
    doc = post(client, make_pdf(tmp_path / "x.pdf")).json()["doc_id"]
    assert client.get(f"/upload/{doc}").json()["stage"] == "ready"
    assert client.delete(f"/upload/{doc}").status_code == 204 and client.get(f"/upload/{doc}").status_code == 404


# ---- isolation from the shared corpus (needs Postgres) ----------------------------------------------------------

@pytest.mark.db
def test_uploads_stay_out_of_shared_search_catalog_and_listing():
    from fastapi.testclient import TestClient as TC

    import api.main as main
    from ingest.chunk_embed import embed_passages
    from rag.db import connect
    from rag.retrieval.doc_select import load_catalog
    from rag.retrieval.hybrid import hybrid_search

    doc = "UPLOAD_deadbeef0001"
    text = "Zanzibar quokka turbine maintenance interval is nine thousand hours."
    emb = embed_passages([text])[0]
    try:
        with connect() as conn:
            conn.execute("INSERT INTO documents (doc_id, title, s3_key, num_pages, tree) VALUES (%s,%s,%s,%s,'[]')",
                         (doc, "My private PDF", "x", 1))
            conn.execute("INSERT INTO chunks (doc_id, node_id, pages, text, embedding) VALUES (%s,%s,%s,%s,%s)",
                         (doc, "0001", [1], text, emb))
        q = "zanzibar quokka turbine maintenance interval"
        assert doc not in {h.doc_id for h in hybrid_search(q)}                      # unscoped = corpus only
        assert doc not in {h.doc_id for h in hybrid_search(q, ["AMD_2022_10K"])}
        assert [h.doc_id for h in hybrid_search(q, [doc])] == [doc]                  # named = searched
        load_catalog.cache_clear()
        assert doc not in load_catalog() and doc not in load_catalog(("AMD_2022_10K",))
        load_catalog.cache_clear()
        with TC(main.app) as c:
            assert doc not in {d["doc_id"] for d in c.get("/documents").json()}
            assert c.get("/health").json()["documents"] == len({d["doc_id"] for d in c.get("/documents").json()})
    finally:
        up.delete_index(doc)
        with connect() as conn:
            row = conn.execute("SELECT count(*) FROM documents WHERE doc_id = %s", (doc,)).fetchone()
            left = row[0] if row else 0
        assert left == 0                                   # only this test's own row; real uploads are left alone


def test_pipeline_reloads_doc_metadata_when_a_named_document_is_new(monkeypatch):
    from rag import pipeline
    from rag.routing.base import DocHit

    old = {"A": DocHit("A", "A", "10-K", 5)}
    new = old | {"UPLOAD_x": DocHit("UPLOAD_x", "t", "Filing", 9)}

    class Meta:
        reloads = 0

        def __call__(self):
            return new if self.reloads else old

        def cache_clear(self):
            self.reloads += 1
    meta = Meta()
    monkeypatch.setattr(pipeline, "_doc_meta", meta)
    assert pipeline.doc_meta() is old and meta.reloads == 0           # nothing named: cached copy
    assert pipeline.doc_meta(["A"]) is old and meta.reloads == 0      # known document: cached copy
    assert "UPLOAD_x" in pipeline.doc_meta(["UPLOAD_x"]) and meta.reloads == 1
