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

st.set_page_config(page_title="PDF QA", layout="wide")


@st.cache_data(ttl=60)
def documents():
    return httpx.get(f"{API}/documents", timeout=10).json()


@st.cache_data(ttl=30)
def health():
    return httpx.get(f"{API}/health", timeout=10).json()


def ready_uploads() -> dict[str, dict]:
    """doc_id -> {title, pages, kept} of every finished upload on the server, newest first; kept = the PDF bank."""
    try:
        r = httpx.get(f"{API}/uploads", timeout=10)
    except httpx.HTTPError:
        return {}
    return {u["doc_id"]: u for u in r.json()} if r.status_code == 200 else {}


def upload_status(doc_id: str) -> dict | None:
    try:
        r = httpx.get(f"{API}/upload/{doc_id}", timeout=10)
    except httpx.HTTPError:
        return None
    return r.json() if r.status_code == 200 else None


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
uploads = ready_uploads()   # asked of the server on every run, so uploads survive a reload and show up in the dropdown
with st.sidebar:
    st.header("Settings")
    system = st.radio("System", h["systems"], index=h["systems"].index("C"),
                      format_func=lambda s: {"A": "A · vector only", "B": "B · tree only", "C": "C · routed (Haiku)"}[s])
    st.subheader("PDFs")
    box = st.empty()
    nonce = st.session_state.get("uploader_n", 0)
    f = st.file_uploader("Upload a PDF and ask about it", type=["pdf"], key=f"uploader{nonce}",
                         help="Text PDFs up to 50 MB and 300 pages. It never joins the shared filings, but it stays until you remove it, and anyone using this app can select or remove it. 📚 PDFs belong to the PDF bank and cannot be removed here.")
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
                res = track(info["doc_id"], box)
                if res["stage"] == "ready":
                    st.session_state.pinned = [info["doc_id"]]   # ask about the new document right away
                    st.session_state.uploader_n = nonce + 1
                    if res.get("warning"):
                        st.session_state.upload_note = res["warning"]
                    st.rerun()
                box.error(res["message"])
                discard(info["doc_id"])
    if note := st.session_state.pop("upload_note", None):
        st.warning(note)
    mine = {d: u for d, u in uploads.items() if not u.get("kept")}
    bank = {d: u for d, u in uploads.items() if u.get("kept")}
    titles = ({d: f"📄 {u['title']}" for d, u in mine.items()} | {d: f"📚 {u['title']}" for d, u in bank.items()}
              | {d["doc_id"]: d["title"] for d in docs})   # your uploads, the PDF bank, then the filings
    st.session_state.pinned = [d for d in st.session_state.get("pinned", []) if d in titles]
    pinned = st.multiselect("Pin documents (optional)", list(titles), key="pinned", format_func=lambda d: titles[d])
    if st.session_state.get("confirm_rm") not in pinned:   # a question left open by changing the selection is dropped
        st.session_state.pop("confirm_rm", None)
    for d in pinned:   # an upload is removed from the list itself: select it, press remove, confirm (the PDF bank is permanent)
        if d not in mine:
            continue
        if st.session_state.get("confirm_rm") != d:
            if st.button(f"🗑 Remove “{mine[d]['title']}”", key=f"rm-{d}"):
                st.session_state.confirm_rm = d
                st.rerun()
            continue
        st.warning(f"Remove “{mine[d]['title']}” permanently? Its index, PDF and page images are deleted and it cannot be restored.")
        yes, no = st.columns(2)
        if no.button("Cancel", key=f"rm-no-{d}"):
            st.session_state.pop("confirm_rm")
            st.rerun()
        if yes.button("Yes, remove", key=f"rm-yes-{d}", type="primary"):
            r = httpx.delete(f"{API}/upload/{d}", timeout=30)
            if r.status_code in (204, 404):
                st.session_state.pop("confirm_rm")
                st.rerun()   # the next run no longer lists it, so it also drops out of the selection
            st.error(r.json().get("detail", "The document could not be removed."))
    st.caption(f"{h['documents']} documents · spent ${h['spent_usd']:.2f} of ${h['spend_cap_usd']:.0f} cap")
    if st.button("New conversation"):
        st.session_state.messages = []

st.title("Ask the PDFs")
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
