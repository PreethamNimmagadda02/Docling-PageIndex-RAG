"""Streamlit chat over the filings, with cited pages and highlighted blocks.

    uv run streamlit run ui/app.py      (expects the API on RAG_API, default http://127.0.0.1:8077)
"""
from __future__ import annotations

import json
import os
import re
import time

import httpx
import streamlit as st

API = os.environ.get("RAG_API", "http://127.0.0.1:8077")
CITE = re.compile(r"<cite[^>]*/?>(</cite>)?")

st.set_page_config(page_title="Filing QA", layout="wide")


@st.cache_data(ttl=60)
def documents():
    return httpx.get(f"{API}/documents", timeout=10).json()


@st.cache_data(ttl=30)
def health():
    return httpx.get(f"{API}/health", timeout=10).json()


def upload_status(doc_id: str) -> dict | None:
    try:
        r = httpx.get(f"{API}/upload/{doc_id}", timeout=10)
    except httpx.HTTPError:
        return None
    return r.json() if r.status_code == 200 else None


def remember_uploads():
    """Keep the upload ids in the page URL so a browser reload finds the documents again."""
    ids = list(st.session_state.uploads)
    if ids:
        st.query_params["up"] = ",".join(ids)
    elif "up" in st.query_params:
        del st.query_params["up"]


def track(doc_id: str, box) -> dict:
    """Poll an indexing job until it ends (about a minute per 50 pages) and show its progress."""
    t0 = time.time()
    while True:
        st_ = upload_status(doc_id) or {"stage": "failed", "message": "The server stopped answering."}
        if st_["stage"] in ("ready", "failed") or time.time() - t0 > 3600:
            return st_
        box.info(f"**{st_['stage'].capitalize()}** · {st_['message']} ({st_.get('elapsed', 0):.0f}s)")
        time.sleep(2)


def discard(doc_id: str):
    """Remove a failed upload's leftover status file and log from the server."""
    try:
        httpx.delete(f"{API}/upload/{doc_id}", timeout=30)
    except httpx.HTTPError:
        pass


def add_upload(info: dict):
    st.session_state.uploads[info["doc_id"]] = {"title": info["title"], "pages": info.get("pages")}
    remember_uploads()


def sse_events(payload: dict):
    with httpx.stream("POST", f"{API}/chat", json=payload, timeout=httpx.Timeout(300, connect=10)) as r:
        r.raise_for_status()
        event = None
        for line in r.iter_lines():
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: ") and event:
                yield event, json.loads(line[6:])


def show_citations(res: dict, key: str):
    cites = res.get("citations") or []
    meta = f"path **{res['path']}** · system {res['system']} · ${res['cost']:.4f} · {res['latency']:.1f}s"
    if res.get("standalone_question"):
        meta += f" · searched: _{res['standalone_question']}_"
    st.caption(meta)
    if not cites:
        return
    uniq = {}
    for c in cites:
        uniq.setdefault((c["doc_id"], c["page"], c["block"]), c)
    with st.expander(f"{len(uniq)} citation(s)", expanded=False):
        for i, c in enumerate(uniq.values(), 1):
            flag = "" if c["in_context"] else "  ⚠️ not in retrieved context"
            st.markdown(f"**[{i}] {c['doc_id']} · page {c['page']}**{flag}\n\n> {c['sentence'][:300]}")
            if c.get("block_text"):
                st.code(c["block_text"][:1200], language=None)
            params = {"refs": [c["block"]]} if c.get("block") else {}
            url = httpx.URL(f"{API}/page/{c['doc_id']}/{c['page']}", params=params)
            if st.toggle("Show page", key=f"{key}-{i}"):
                st.image(str(url), use_container_width=True)


h = health()
docs = documents()
st.session_state.setdefault("uploads", {})   # doc_id -> {title, pages} of this browser session's PDFs
if "restored" not in st.session_state:       # a reload keeps the ids in the URL (?up=id1,id2)
    st.session_state.restored = True
    for d in filter(None, st.query_params.get("up", "").split(",")):
        info = upload_status(d)
        if info and info["stage"] != "failed":
            add_upload(info)
            if info["stage"] != "ready":
                st.session_state.setdefault("tracking", []).append(d)
with st.sidebar:
    st.header("Settings")
    system = st.radio("System", h["systems"], index=h["systems"].index("C"),
                      format_func=lambda s: {"A": "A · vector only", "B": "B · tree only", "C": "C · routed (Haiku)",
                                             "D": "D · routed (Jev)"}[s])
    st.subheader("Your PDFs")
    box = st.empty()
    for d in st.session_state.pop("tracking", []):   # finish watching a job started before a reload
        res = track(d, box)
        box.empty()
        if res["stage"] == "ready":
            st.session_state.pinned = [d]
        else:
            st.session_state.uploads.pop(d, None)
            remember_uploads()
            box.error(res["message"])
            discard(d)
    nonce = st.session_state.get("uploader_n", 0)
    f = st.file_uploader("Upload a PDF and ask about it", type=["pdf"], key=f"uploader{nonce}",
                         help="Text PDFs up to 50 MB and 300 pages. Only you can ask about it; it never joins the shared filings.")
    if f is not None and st.button("Upload and index", type="primary"):
        try:
            r = httpx.post(f"{API}/upload", files={"file": (f.name, f.getvalue(), "application/pdf")}, timeout=300)
        except httpx.HTTPError as e:
            box.error(f"Upload failed: {e}")
        else:
            if r.status_code != 202:
                box.error(r.json().get("detail", "Upload failed."))
            else:
                info = r.json()
                add_upload(info)
                res = track(info["doc_id"], box)
                if res["stage"] == "ready":
                    st.session_state.pinned = [info["doc_id"]]   # ask about the new document right away
                    st.session_state.uploader_n = nonce + 1
                    if res.get("warning"):
                        st.session_state.upload_note = res["warning"]
                    st.rerun()
                st.session_state.uploads.pop(info["doc_id"], None)
                remember_uploads()
                box.error(res["message"])
                discard(info["doc_id"])
    if note := st.session_state.pop("upload_note", None):
        st.warning(note)
    for d, u in list(st.session_state.uploads.items()):
        c1, c2 = st.columns([4, 1])
        c1.caption(f"📄 {u['title']}" + (f" · {u['pages']} pages" if u.get("pages") else ""))
        if c2.button("✕", key=f"rm-{d}", help="Remove this document"):
            httpx.delete(f"{API}/upload/{d}", timeout=30)
            st.session_state.uploads.pop(d)
            st.session_state.pinned = [x for x in st.session_state.get("pinned", []) if x != d]
            remember_uploads()
            st.rerun()
    titles = {d["doc_id"]: d["title"] for d in docs} | {d: u["title"] for d, u in st.session_state.uploads.items()}
    st.session_state.pinned = [d for d in st.session_state.get("pinned", []) if d in titles]
    pinned = st.multiselect("Pin documents (optional)", list(titles), key="pinned", format_func=lambda d: titles[d])
    st.caption(f"{h['documents']} documents · spent ${h['spent_usd']:.2f} of ${h['spend_cap_usd']:.0f} cap")
    if st.button("New conversation"):
        st.session_state.messages = []

st.title("Ask the filings")
st.session_state.setdefault("messages", [])
for i, m in enumerate(st.session_state.messages):
    with st.chat_message(m["role"]):
        st.markdown(m.get("rendered") or m["content"])
        if m.get("result"):
            show_citations(m["result"], key=f"h{i}")

if q := st.chat_input("Ask about a filing, e.g. What was AMD's FY2022 revenue?"):
    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
    st.session_state.messages.append({"role": "user", "content": q})
    with st.chat_message("user"):
        st.markdown(q)
    with st.chat_message("assistant"):
        status, box = st.empty(), st.empty()
        text, result = "", None
        try:
            for event, data in sse_events({"question": q, "history": history, "doc_filter": pinned or None,
                                           "system": system}):
                if event == "route":
                    status.caption(f"path: {data} …")
                elif event == "token":
                    text += data
                    box.markdown(CITE.sub("", text) + "▌")
                elif event == "result":
                    result = data
                elif event == "error":
                    st.error(data)
        except httpx.HTTPError as e:
            st.error(f"API error: {e}")
        status.empty()
        if result:
            box.markdown(result["rendered"])
            show_citations(result, key=f"n{len(st.session_state.messages)}")
            st.session_state.messages.append({"role": "assistant", "content": result["answer"],
                                              "rendered": result["rendered"], "result": result})
