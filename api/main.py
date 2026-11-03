"""FastAPI service: POST /chat (SSE), page images with block highlights, documents.

    uv run uvicorn api.main:app --port 8077

Uploads: POST /upload (a PDF) starts a background indexing job; GET /upload/{id} reports progress; the document is
then searched by passing its id in /chat's doc_filter. DELETE /upload/{id} removes it. Uploads are not listed in
/documents and never join the shared corpus.
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import re
import sys
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

import config
from ingest import upload as uploads
from rag import llm
from rag.db import connect
from rag.generate.citations import render
from rag.storage import NotFound, page_key, pdf_key, store

app = FastAPI(title="RAG over long PDFs: Docling + PageIndex")
DOC_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")
UPLOAD_JOBS: dict[str, asyncio.Task] = {}  # running or queued indexing jobs of this server process
_slot: asyncio.Semaphore | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[dict] = Field(default_factory=list)
    doc_filter: list[str] | None = None
    system: str = "C"


def _sse(event: str, data) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n".encode()


@app.get("/health")
def health():
    with connect() as conn:
        row = conn.execute("SELECT count(*) FROM documents WHERE doc_id NOT LIKE %s", (config.UPLOAD_LIKE,)).fetchone()
        docs = row[0] if row else 0
    return {"ok": True, "documents": docs, "systems": ["A", "B", "C"], "spent_usd": round(llm.spent(), 4),
            "spend_cap_usd": config.SPEND_CAP_USD}


@app.get("/documents")
def documents():
    with connect() as conn:
        rows = conn.execute("SELECT doc_id, title, num_pages, description FROM documents WHERE doc_id NOT LIKE %s ORDER BY doc_id",
                            (config.UPLOAD_LIKE,)).fetchall()
    return [{"doc_id": d, "title": t, "num_pages": n, "description": desc} for d, t, n, desc in rows]


@app.middleware("http")
async def limit_upload_size(request: Request, call_next):
    """Refuse an oversized upload from its Content-Length before the body is read."""
    if request.method == "POST" and request.url.path == "/upload":
        try:
            declared = int(request.headers.get("content-length", "0"))
        except ValueError:
            declared = 0
        if declared > config.UPLOAD_MAX_MB * 1024 * 1024 + 65536:
            return JSONResponse({"detail": f"The file is larger than the {config.UPLOAD_MAX_MB} MB limit."}, status_code=413)
    return await call_next(request)


def _active_jobs() -> list[str]:
    return [d for d, t in UPLOAD_JOBS.items() if not t.done()]


async def _run_upload_job(doc_id: str) -> None:
    """One indexing job at a time (Docling is memory heavy); the job writes its own progress file."""
    global _slot
    _slot = _slot or asyncio.Semaphore(1)
    async with _slot:
        config.LOG_DIR.mkdir(exist_ok=True)
        with (config.LOG_DIR / f"upload_{doc_id}.log").open("wb") as log:
            proc = await asyncio.create_subprocess_exec(sys.executable, "-m", "ingest.upload", doc_id,
                                                        cwd=config.ROOT, stdout=log, stderr=log)
            try:
                code = await proc.wait()
            except asyncio.CancelledError:  # server shutting down: do not leave an orphan holding gigabytes
                proc.kill()
                raise
    st = uploads.read_status(doc_id)
    if code != 0 and (st is None or st["stage"] not in uploads.TERMINAL):
        uploads.write_status(doc_id, stage="failed", message=f"Indexing stopped unexpectedly (exit code {code}).")


def _upload_view(doc_id: str) -> dict:
    st = uploads.read_status(doc_id)
    if st is None:
        raise HTTPException(404, "unknown upload")
    job = UPLOAD_JOBS.get(doc_id)
    if st["stage"] not in uploads.TERMINAL and (job is None or job.done()):  # e.g. the server restarted mid-job
        st = uploads.write_status(doc_id, stage="failed", message="Indexing was interrupted. Please upload the PDF again.")
    return {"doc_id": doc_id, "title": st.get("title"), "stage": st["stage"], "message": st.get("message"),
            "pages": st.get("pages"), "warning": st.get("warning"), "elapsed": round(time.time() - st["created"], 1)}


@app.post("/upload", status_code=202)
async def upload_pdf(file: UploadFile = File(...)):
    """Accept a PDF, validate it, and start indexing in the background. Poll GET /upload/{doc_id}."""
    if len(_active_jobs()) >= config.UPLOAD_MAX_PENDING:
        raise HTTPException(429, "Too many documents are being processed. Try again in a few minutes.")
    limit = config.UPLOAD_MAX_MB * 1024 * 1024
    doc_id = uploads.new_doc_id()
    fd, name = tempfile.mkstemp(prefix="rag-upload-", suffix=".pdf")  # validated here, then moved into storage
    os.close(fd)
    tmp = Path(name)
    try:
        size = 0
        with tmp.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"The file is larger than the {config.UPLOAD_MAX_MB} MB limit.")
                out.write(chunk)
        pages = await asyncio.to_thread(uploads.validate_pdf, tmp)
        await asyncio.to_thread(store().put_file, pdf_key(doc_id), tmp)
    except uploads.UploadError as e:
        raise HTTPException(400, str(e)) from e
    finally:
        tmp.unlink(missing_ok=True)
    title = uploads.clean_title(file.filename)
    uploads.write_status(doc_id, stage="queued", title=title, pages=pages, message="Waiting to start.")
    UPLOAD_JOBS[doc_id] = asyncio.create_task(_run_upload_job(doc_id))
    return _upload_view(doc_id)


@app.get("/uploads")
def list_uploads():
    """Uploads that finished indexing, newest first, so they can be selected again after a reload; `kept` marks the
    PDF bank. There is no login: every upload is listed to every client of this API."""
    return uploads.list_ready()


@app.get("/upload/{doc_id}")
def upload_status(doc_id: str):
    if not uploads.is_upload_id(doc_id):
        raise HTTPException(404, "unknown upload")
    return _upload_view(doc_id)


@app.delete("/upload/{doc_id}", status_code=204)
async def delete_upload(doc_id: str):
    """Remove an uploaded document (index, PDF and page images). Refused (409) while it is still being indexed and
    (403) when it is part of the PDF bank."""
    status = uploads.read_status(doc_id)
    if not uploads.is_upload_id(doc_id) or status is None:
        raise HTTPException(404, "unknown upload")
    job = UPLOAD_JOBS.get(doc_id)
    if job and not job.done():
        cur_status = uploads.read_status(doc_id) or status
        if cur_status["stage"] in uploads.TERMINAL:  # final status is written just before the process exits
            await asyncio.wait({job}, timeout=15)
        if not job.done():
            raise HTTPException(409, "The document is still being processed.")
    try:
        await asyncio.to_thread(uploads.delete_upload, doc_id)
    except uploads.UploadError as e:
        raise HTTPException(403, str(e)) from e
    UPLOAD_JOBS.pop(doc_id, None)
    return Response(status_code=204)


@app.post("/chat")
async def chat(req: ChatRequest):
    from rag.pipeline import SYSTEMS, answer

    if req.system not in SYSTEMS:
        raise HTTPException(400, f"system must be one of {SYSTEMS}")
    if req.doc_filter and not all(DOC_RE.match(d) for d in req.doc_filter):
        raise HTTPException(400, "bad doc_filter")
    queue: asyncio.Queue = asyncio.Queue()

    async def run():
        try:
            await answer(req.question, history=req.history, doc_filter=req.doc_filter or None, system=req.system,
                         on_event=lambda kind, payload: queue.put_nowait((kind, payload)))
        except Exception as e:  # surfaced to the client as an SSE error event
            queue.put_nowait(("error", f"{type(e).__name__}: {e}"))
        finally:
            queue.put_nowait(("end", None))

    async def stream():
        task = asyncio.create_task(run())
        try:
            while True:
                kind, payload = await queue.get()
                if kind == "end":
                    break
                if kind == "done":
                    res = payload
                    yield _sse("result", {
                        "answer": res.answer, "rendered": render(res.answer, res.citations),
                        "citations": [asdict(c) for c in res.citations], "path": res.path, "system": res.system,
                        "cost": res.cost, "latency": res.latency, "retrieved_pages": res.retrieved_pages[:10],
                        "standalone_question": res.trace.get("standalone_question"),
                        "route": res.trace.get("route"), "gate": res.trace.get("gate"),
                        "shortlist": res.trace.get("shortlist")})
                else:
                    yield _sse(kind, payload)
        finally:
            task.cancel()  # no-op once finished

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/page/{doc_id}/{page_no}")
def page_image(doc_id: str, page_no: int, refs: list[str] = Query(default=[])):
    """Page PNG; with ?refs=... the cited blocks are outlined (bbox overlay via Pillow)."""
    if not DOC_RE.match(doc_id):
        raise HTTPException(400, "bad doc_id")
    try:
        data = store().get_bytes(page_key(doc_id, page_no))
    except NotFound:
        raise HTTPException(404, "page image not found") from None
    if not refs:
        return Response(data, media_type="image/png")
    from PIL import Image, ImageDraw

    with connect() as conn:
        boxes = conn.execute("SELECT bbox FROM blocks WHERE doc_id = %s AND page_no = %s AND ref = ANY(%s)",
                             (doc_id, page_no, refs)).fetchall()
    img = Image.open(io.BytesIO(data)).convert("RGB")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    w, h = img.size
    for (bb,) in boxes:
        x0, y0, x1, y1 = bb[0] * w, bb[1] * h, bb[2] * w, bb[3] * h
        draw.rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], fill=(255, 214, 0, 70), outline=(230, 120, 0, 255), width=3)
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png")
