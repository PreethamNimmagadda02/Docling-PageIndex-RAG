"""User-uploaded PDFs: validation, status files, the indexing job and cleanup.

A finished upload can be marked as part of the PDF bank (`python -m ingest.upload --bank add ID ...`): it stays listed
with the filings and cannot be removed from the UI or the API. Like every upload it is searched only when pinned.

The API stores the PDF in object storage as pdfs/UPLOAD_<hex>.pdf and starts this job in its own process (Docling
is memory heavy, so it must not share the API process):

    python -m ingest.upload UPLOAD_ab12cd34ef56

The job runs the same steps as the filings: parse -> section tree, chunks and embeddings -> Postgres -> Haiku
summaries. Progress goes to uploads/<doc_id>.json in storage, which the API serves. An uploaded document is searched
only when a chat names it in doc_filter; it never joins the shared corpus.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
import uuid
from pathlib import Path

import config
from rag.storage import STATUS_PREFIX, NotFound, pages_prefix, parsed_key, pdf_key, status_key, store

TERMINAL = ("ready", "failed")
STAGES = ("queued", "parsing", "indexing", "summarizing", "ready", "failed")


class UploadError(ValueError):
    """The PDF was refused; the message is safe to show to the user."""


def new_doc_id() -> str:
    return f"{config.UPLOAD_PREFIX}{uuid.uuid4().hex[:12]}"


def is_upload_id(doc_id: str) -> bool:
    return re.fullmatch(re.escape(config.UPLOAD_PREFIX) + r"[0-9a-f]{12}", doc_id) is not None


def clean_title(filename: str | None) -> str:
    """Display title from the uploaded file name (never used as a path)."""
    name = re.split(r"[\\/]", filename or "")[-1]
    name = re.sub(r"\.pdf$", "", name, flags=re.I)
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    return " ".join(name.split())[:120] or "Uploaded PDF"


def validate_pdf(path: Path) -> int:
    """Page count of a readable, unencrypted PDF within the page limit; UploadError otherwise."""
    import pypdfium2 as pdfium

    with path.open("rb") as f:
        if f.read(5) != b"%PDF-":
            raise UploadError("That file is not a PDF.")
    try:
        pdf = pdfium.PdfDocument(str(path))
        try:
            pages = len(pdf)
        finally:
            pdf.close()
    except pdfium.PdfiumError as e:
        msg = str(e).lower()
        if "password" in msg:
            raise UploadError("The PDF is password-protected; remove the password and upload it again.") from e
        raise UploadError("The PDF could not be read; it may be damaged.") from e
    if pages == 0:
        raise UploadError("The PDF has no pages.")
    if pages > config.UPLOAD_MAX_PAGES:
        raise UploadError(f"The PDF has {pages} pages; the limit is {config.UPLOAD_MAX_PAGES}.")
    return pages


def read_status(doc_id: str) -> dict | None:
    try:
        return json.loads(store().get_bytes(status_key(doc_id)))
    except (NotFound, json.JSONDecodeError):
        return None


def list_ready() -> list[dict]:
    """Finished uploads, newest first: what a UI offers again after a reload."""
    found = []
    for key in store().list(STATUS_PREFIX):
        doc_id = key.removeprefix(STATUS_PREFIX).removesuffix(".json")
        st = read_status(doc_id) if is_upload_id(doc_id) else None
        if st and st.get("stage") == "ready":
            found.append(st)
    found.sort(key=lambda s: s.get("created", 0), reverse=True)
    return [{"doc_id": s["doc_id"], "title": s.get("title"), "pages": s.get("pages"), "kept": bool(s.get("kept"))} for s in found]


def write_status(doc_id: str, **fields) -> dict:
    """Merge fields into the status object (one PUT, so a reader never sees half of it)."""
    st = read_status(doc_id) or {"doc_id": doc_id, "created": time.time()}
    st.update(fields, updated=time.time())
    assert st.get("stage") in STAGES, st.get("stage")
    store().put_bytes(status_key(doc_id), json.dumps(st).encode())
    return st


def delete_index(doc_id: str) -> None:
    """Remove the document's rows and derived objects (parsed JSON, page images); keeps the PDF and status."""
    from rag.db import connect

    with connect() as conn:
        for table in ("chunks", "blocks", "pages", "documents"):
            conn.execute(f"DELETE FROM {table} WHERE doc_id = %s", (doc_id,))
    store().delete(parsed_key(doc_id))
    store().delete_prefix(pages_prefix(doc_id))


def delete_upload(doc_id: str) -> None:
    """Remove an uploaded document completely: database rows, PDF, parsed JSON, page images, status, log."""
    assert is_upload_id(doc_id), doc_id
    if (read_status(doc_id) or {}).get("kept"):
        raise UploadError("This PDF is part of the PDF bank and cannot be removed.")
    delete_index(doc_id)
    store().delete(pdf_key(doc_id))
    store().delete(status_key(doc_id))
    (config.LOG_DIR / f"upload_{doc_id}.log").unlink(missing_ok=True)


def has_text_layer(doc_id: str) -> bool:
    """False for a scanned PDF: OCR is off, so a page without a text layer would index as nothing."""
    from docling_core.types.doc import DoclingDocument

    with store().local_copy(parsed_key(doc_id)) as parsed:
        doc = DoclingDocument.load_from_json(parsed)
    chars = sum(len(t.text) for t in doc.texts) + sum(len(c.text) for t in doc.tables for c in t.data.table_cells)
    return chars >= config.UPLOAD_MIN_CHARS_PER_PAGE * max(doc.num_pages(), 1)


def run_job(doc_id: str) -> None:
    from ingest.parse import parse_one
    from ingest.run import ingest
    from rag.db import apply_schema

    st = read_status(doc_id) or {}
    title = st.get("title") or "Uploaded PDF"
    t0 = time.time()
    try:
        apply_schema()
        write_status(doc_id, stage="parsing", message="Reading the PDF (layout, tables and page images). This is the slow step.")
        parse_one(doc_id)
        if not has_text_layer(doc_id):
            raise UploadError("The PDF has no text layer (it looks like a scan). OCR is not enabled, so it cannot be searched.")
        write_status(doc_id, stage="indexing", message="Building the section tree and search index.")
        stats = ingest(doc_id, title=title)
        write_status(doc_id, stage="summarizing", pages=stats["pages"], message="Summarising sections so the assistant can navigate.")
        warning = None
        try:
            from ingest.summarize import summarize_doc
            done = asyncio.run(summarize_doc(doc_id, title=title)) or {}
            if done.get("failed"):
                warning = (f"{done['failed']} of {done['nodes']} section summaries were skipped because the API was busy; "
                           "answers still work.")
        except Exception as e:  # the document is searchable without summaries; say so instead of failing
            warning = f"Section summaries were skipped ({type(e).__name__}); answers still work."
        write_status(doc_id, stage="ready", message="Ready. Ask a question about this document.", warning=warning,
                     pages=stats["pages"], seconds=round(time.time() - t0, 1))
    except Exception as e:
        shown = str(e) if isinstance(e, UploadError) else f"Indexing failed ({type(e).__name__}: {str(e)[:200]})"
        write_status(doc_id, stage="failed", message=shown)
        delete_index(doc_id)  # no half-indexed document stays searchable
        store().delete(pdf_key(doc_id))  # a failed upload keeps only its status object and log
        raise SystemExit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("doc_id", nargs="+")
    ap.add_argument("--bank", choices=["add", "remove"], help="mark finished uploads as part of the PDF bank (or take them out) instead of indexing")
    a = ap.parse_args()
    bad = [d for d in a.doc_id if not is_upload_id(d)]
    if bad:
        raise SystemExit(f"not an upload id: {bad[0]}")
    if a.bank:
        for d in a.doc_id:
            if (read_status(d) or {}).get("stage") != "ready":
                raise SystemExit(f"{d} is not a finished upload")
            write_status(d, kept=a.bank == "add")
            print(f"{d}: {'in' if a.bank == 'add' else 'out of'} the PDF bank")
    elif len(a.doc_id) != 1:
        raise SystemExit("index one upload at a time")
    else:
        run_job(a.doc_id[0])
