"""FastAPI service: POST /chat (SSE), page images with block highlights, block lookups, documents.

    uv run uvicorn api.main:app --port 8000
"""
from __future__ import annotations

import asyncio
import io
import json
import re
from dataclasses import asdict

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

import config
from rag import llm
from rag.db import connect
from rag.generate.citations import render

app = FastAPI(title="RAG over long PDFs: Docling + PageIndex")
DOC_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[dict] = Field(default_factory=list)
    doc_filter: list[str] | None = None
    system: str = "C"


def _sse(event: str, data) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n".encode()


def _systems() -> list[str]:
    from rag.routing.jev_router import jev_available
    return ["A", "B", "C"] + (["D"] if jev_available() else [])


@app.get("/health")
def health():
    with connect() as conn:
        docs = conn.execute("SELECT count(*) FROM documents").fetchone()[0]
    return {"ok": True, "documents": docs, "systems": _systems(), "spent_usd": round(llm.spent(), 4),
            "spend_cap_usd": config.SPEND_CAP_USD}


@app.get("/documents")
def documents():
    with connect() as conn:
        rows = conn.execute("SELECT doc_id, title, num_pages, description FROM documents ORDER BY doc_id").fetchall()
    return [{"doc_id": d, "title": t, "num_pages": n, "description": desc} for d, t, n, desc in rows]


@app.post("/chat")
async def chat(req: ChatRequest):
    from rag.pipeline import SYSTEMS, answer

    if req.system not in SYSTEMS:
        raise HTTPException(400, f"system must be one of {SYSTEMS}")
    if req.doc_filter and not all(DOC_RE.match(d) for d in req.doc_filter):
        raise HTTPException(400, "bad doc_filter")
    queue: asyncio.Queue = asyncio.Queue()

    def on_event(kind, payload):
        queue.put_nowait((kind, payload))

    async def run():
        try:
            await answer(req.question, history=req.history, doc_filter=req.doc_filter or None,
                         system=req.system, on_event=on_event)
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
            if not task.done():
                task.cancel()

    return StreamingResponse(stream(), media_type="text/event-stream")


def _page_path(doc_id: str, page_no: int):
    if not DOC_RE.match(doc_id):
        raise HTTPException(400, "bad doc_id")
    p = config.PAGES_DIR / doc_id / f"{page_no}.png"
    if not p.resolve().is_relative_to(config.PAGES_DIR.resolve()) or not p.exists():
        raise HTTPException(404, "page image not found")
    return p


@app.get("/page/{doc_id}/{page_no}")
def page_image(doc_id: str, page_no: int, refs: list[str] = Query(default=[])):
    """Page PNG; with ?refs=... the cited blocks are outlined (bbox overlay via Pillow)."""
    path = _page_path(doc_id, page_no)
    if not refs:
        return Response(path.read_bytes(), media_type="image/png")
    from PIL import Image, ImageDraw

    with connect() as conn:
        boxes = conn.execute("SELECT bbox FROM blocks WHERE doc_id = %s AND page_no = %s AND ref = ANY(%s)",
                             (doc_id, page_no, refs)).fetchall()
    img = Image.open(path).convert("RGB")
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


@app.get("/blocks/{doc_id}")
def block(doc_id: str, ref: str):
    with connect() as conn:
        row = conn.execute("SELECT page_no, bbox FROM blocks WHERE doc_id = %s AND ref = %s", (doc_id, ref)).fetchone()
    if row is None:
        raise HTTPException(404, "block not found")
    return {"doc_id": doc_id, "ref": ref, "page_no": row[0], "bbox": list(row[1])}
