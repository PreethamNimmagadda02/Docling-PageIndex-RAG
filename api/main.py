"""FastAPI service: POST /chat (SSE), page images with block highlights, documents.

    uv run uvicorn api.main:app --port 8077

Documents: GET /documents lists every document (your uploads first, then the evaluation filings) with its category,
PATCH /documents/{id} sets or clears that category; POST /upload (a PDF)
starts a background indexing job and GET /upload/{id} reports its progress; GET /documents/{id}/pdf returns the original
PDF; DELETE /documents/{id} removes a document (any except the evaluation filings). A question names documents in
/chat's doc_filter; with none named it searches every document (the library scope; the evaluation scripts call the
pipeline with the filings scope instead).

The web app (ui/web) is served at /, after every API route.

Conversations: PUT /conversations/{id} saves one (the UI sends the whole conversation after each answer; the first
save with an answer also names it, with Haiku), PATCH /conversations/{id} renames it, GET /conversations lists them,
GET /conversations/{id} opens one and DELETE /conversations/{id} removes it.
"""
from __future__ import annotations

import asyncio
import io
import json
import re
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import config
from ingest import upload as uploads
from rag import conversations, llm
from ingest.corpus import CORPUS_IDS
from rag.db import apply_schema, connect
from rag.generate.citations import render
from rag.storage import NotFound, page_key, pdf_key, store

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Bring the schema up to date before the first request (it is idempotent), so a new column such as a
    document's category exists in a database made before it."""
    await asyncio.to_thread(apply_schema)
    yield


app = FastAPI(title="RAG over long PDFs: Docling + PageIndex", lifespan=lifespan)
CATEGORY_MAX = 40
DOC_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")
UPLOAD_JOBS: dict[str, asyncio.Task] = {}  # running or queued indexing jobs of this server process
_slot: asyncio.Semaphore | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[dict] = Field(default_factory=list)
    doc_filter: list[str] | None = None
    system: str = "C"


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=100_000)
    rendered: str | None = Field(default=None, max_length=100_000)
    result: dict | None = None   # an answer's citations, cost and path, as /chat sent them


class CategoryBody(BaseModel):
    category: str | None = Field(max_length=CATEGORY_MAX)   # required; null or "" clears it


class RenameBody(BaseModel):
    title: str = Field(max_length=conversations.TITLE_MAX, pattern=r"[^\s\x1c-\x1f]")   # not empty or only spaces (str.split's whitespace)


class ConversationBody(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=conversations.MAX_MESSAGES)
    system: Literal["A", "B", "C"] = "C"
    doc_ids: list[str] = Field(default_factory=list, max_length=100)


def _sse(event: str, data) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n".encode()


@app.get("/health")
def health():
    with connect() as conn:
        row = conn.execute("SELECT count(*) FROM documents").fetchone()
        docs = row[0] if row else 0
    return {"ok": True, "documents": docs, "systems": ["A", "B", "C"], "spent_usd": round(llm.spent(), 4),
            "spend_cap_usd": config.SPEND_CAP_USD}


@app.get("/documents")
def documents():
    """Every document: the ones you uploaded first (newest first), then the evaluation filings, which cannot be removed."""
    with connect() as conn:
        rows = conn.execute("SELECT doc_id, title, num_pages, description, category FROM documents "
                            "ORDER BY doc_id = ANY(%s), created_at DESC, title", (list(CORPUS_IDS),)).fetchall()
    return [{"doc_id": d, "title": t, "num_pages": n, "description": desc, "category": cat, "removable": d not in CORPUS_IDS}
            for d, t, n, desc, cat in rows]


@app.patch("/documents/{doc_id}")
def set_category(doc_id: str, body: CategoryBody):
    """Put a document in a category of the user's own, or take it out (null or empty). Any document, a filing
    included: a category only groups documents in the library and changes nothing about how they are searched."""
    category = " ".join((body.category or "").split()) or None
    with connect() as conn:
        found = DOC_RE.match(doc_id) and conn.execute("UPDATE documents SET category = %s WHERE doc_id = %s RETURNING doc_id",
                                                      (category, doc_id)).fetchone()
    if not found:
        raise HTTPException(404, "unknown document")
    return {"doc_id": doc_id, "category": category}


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
    if sum(not t.done() for t in UPLOAD_JOBS.values()) >= config.UPLOAD_MAX_PENDING:
        raise HTTPException(429, "Too many documents are being processed. Try again in a few minutes.")
    limit = config.UPLOAD_MAX_MB * 1024 * 1024
    title = uploads.clean_title(file.filename)
    doc_id = uploads.new_doc_id(title)
    with tempfile.TemporaryDirectory(prefix="rag-upload-") as d:  # validated here, then moved into storage
        tmp = Path(d) / "upload.pdf"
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
    uploads.write_status(doc_id, stage="queued", title=title, pages=pages, message="Waiting to start.")
    UPLOAD_JOBS[doc_id] = asyncio.create_task(_run_upload_job(doc_id))
    return _upload_view(doc_id)


@app.get("/upload/{doc_id}")
def upload_status(doc_id: str):
    return _upload_view(doc_id)


@app.delete("/documents/{doc_id}", status_code=204)
async def delete_document(doc_id: str):
    """Remove a document (index, PDF and page images). Refused (403) for the evaluation filings and (409) while it is
    still being indexed."""
    status = uploads.read_status(doc_id)
    with connect() as conn:
        indexed = conn.execute("SELECT 1 FROM documents WHERE doc_id = %s", (doc_id,)).fetchone()
    if not DOC_RE.match(doc_id) or not (status or indexed):
        raise HTTPException(404, "unknown document")
    job = UPLOAD_JOBS.get(doc_id)
    if job and not job.done():
        cur_status = uploads.read_status(doc_id) or status
        if cur_status and cur_status["stage"] in uploads.TERMINAL:  # final status is written just before the process exits
            await asyncio.wait({job}, timeout=15)
        if not job.done():
            raise HTTPException(409, "The document is still being processed.")
    try:
        await asyncio.to_thread(uploads.delete_document, doc_id)
    except uploads.UploadError as e:
        raise HTTPException(403, str(e)) from e
    UPLOAD_JOBS.pop(doc_id, None)
    return Response(status_code=204)


@app.get("/conversations")
def list_conversations(limit: int = Query(50, ge=1, le=200)):
    """Saved conversations, the most recently changed first (without their messages)."""
    return conversations.listing(limit)


@app.get("/conversations/{conv_id}")
def get_conversation(conv_id: str):
    found = conversations.ID_RE.match(conv_id) and conversations.get(conv_id)
    if not found:
        raise HTTPException(404, "unknown conversation")
    return found


@app.put("/conversations/{conv_id}")
async def save_conversation(conv_id: str, body: ConversationBody):
    """Create a conversation or replace its contents (the UI sends the whole conversation after every answer). Until it
    is named, each save asks Haiku for a name; the first question is its name until one comes back."""
    if not conversations.ID_RE.match(conv_id):
        raise HTTPException(400, "bad conversation id")
    if not all(DOC_RE.match(d) for d in body.doc_ids):
        raise HTTPException(400, "bad doc_ids")
    messages = [m.model_dump() for m in body.messages]
    name = None if await asyncio.to_thread(conversations.is_named, conv_id) else await conversations.suggest_name(messages, body.doc_ids)
    return await asyncio.to_thread(conversations.save, conv_id, messages, body.system, body.doc_ids, name)


@app.patch("/conversations/{conv_id}")
def rename_conversation(conv_id: str, body: RenameBody):
    """Rename a conversation; saving it again keeps the name."""
    found = conversations.ID_RE.match(conv_id) and conversations.rename(conv_id, " ".join(body.title.split()))
    if not found:
        raise HTTPException(404, "unknown conversation")
    return found


@app.delete("/conversations/{conv_id}", status_code=204)
def delete_conversation(conv_id: str):
    if not (conversations.ID_RE.match(conv_id) and conversations.delete(conv_id)):
        raise HTTPException(404, "unknown conversation")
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
                         library=True, on_event=lambda kind, payload: queue.put_nowait((kind, payload)))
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


@app.get("/documents/{doc_id}/pdf")
def document_pdf(doc_id: str):
    """The original PDF, shown inline (the browser's own viewer); any document, filing or upload."""
    if not DOC_RE.match(doc_id):
        raise HTTPException(404, "unknown document")
    with connect() as conn:
        row = conn.execute("SELECT title FROM documents WHERE doc_id = %s", (doc_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "unknown document")
    try:
        data = store().get_bytes(pdf_key(doc_id))
    except NotFound:
        raise HTTPException(404, "the PDF is not in storage") from None
    disposition = f"inline; filename*=UTF-8''{quote(row[0])}.pdf"
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": disposition, "Cache-Control": "private, max-age=3600"})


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


# ------------------------------------------------------------------ the web app (ui/web), served last so every API route above wins
class WebFiles(StaticFiles):
    async def get_response(self, path, scope):
        if scope["method"] not in ("GET", "HEAD"):  # an unknown API path stays a 404, as before the app was mounted
            raise HTTPException(404, "Not Found")
        response = await super().get_response(path, scope)
        response.headers.setdefault("Cache-Control", "no-cache")  # revalidate (ETag) so an update shows on the next reload
        return response


app.mount("/", WebFiles(directory=config.ROOT / "ui" / "web", html=True), name="web")
