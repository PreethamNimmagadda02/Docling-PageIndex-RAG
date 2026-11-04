"""Streamlit chat over PDFs (the SEC filings and your own), with cited pages and highlighted blocks.

    uv run streamlit run ui/app.py      (expects the API on RAG_API, default http://127.0.0.1:8077)
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import time
import uuid

import httpx
import streamlit as st

API = os.environ.get("RAG_API", "http://127.0.0.1:8077")
CITE = re.compile(r"<cite[^>]*/?>(</cite>)?")
SHOWN_CONVERSATIONS = 30   # saved conversations listed in the sidebar, newest first

st.set_page_config(page_title="PDF QA", layout="wide")
st.session_state.setdefault("messages", [])
st.session_state.setdefault("conv_id", uuid.uuid4().hex)   # saved under this id after the conversation's first answer
st.session_state.setdefault("system", "C")
st.html("<style>[class*='st-key-conv-'] button, [class*='st-key-conv-'] button > div { justify-content: flex-start; text-align: left; }</style>")   # titles start at the left, like a list


def documents() -> list[dict]:
    """Every document on the server (your uploads first, then the evaluation filings), asked on every run so the list follows it."""
    try:
        r = httpx.get(f"{API}/documents", timeout=10)
    except httpx.HTTPError:
        return []
    return r.json() if r.status_code == 200 else []


def health() -> dict:
    return httpx.get(f"{API}/health", timeout=10).json()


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


def saved_conversations() -> list[dict]:
    """Saved conversations, newest first, asked on every run so the list follows the server."""
    try:
        r = httpx.get(f"{API}/conversations", params={"limit": SHOWN_CONVERSATIONS}, timeout=10)
    except httpx.HTTPError:
        return []
    return r.json() if r.status_code == 200 else []


def start_new() -> None:
    st.session_state.update({"messages": [], "conv_id": uuid.uuid4().hex})


def open_saved(conv_id: str) -> None:
    """Button callback: put a saved conversation on screen, with the system and the pinned documents it was asked with."""
    try:
        r = httpx.get(f"{API}/conversations/{conv_id}", timeout=10)
    except httpx.HTTPError:
        r = None
    if r is None or r.status_code != 200:
        st.session_state.conv_note = "That conversation could not be opened (it may have been deleted)."
        return
    c = r.json()
    st.session_state.update({"messages": c["messages"], "conv_id": conv_id, "system": c["system"], "pinned": c["doc_ids"]})


def save_conversation(system: str, pinned: list[str]) -> None:
    """Save the whole conversation after an answer. A failure is shown but never loses the chat on screen."""
    payload = {"messages": st.session_state.messages, "system": system, "doc_ids": pinned}
    try:
        r = httpx.put(f"{API}/conversations/{st.session_state.conv_id}", json=payload, timeout=30)
    except httpx.HTTPError as e:
        st.toast(f"The conversation could not be saved: {e}", icon="⚠️")
        return
    if r.status_code != 200:
        st.toast(f"The conversation could not be saved (HTTP {r.status_code}).", icon="⚠️")


def plain(text: str) -> str:
    """A title as literal text in a button or message: markdown and $…$ maths in a question are not interpreted."""
    return re.sub(r"([\\`*_$\[\]~])", r"\\\1", text)


def conversation_row(c: dict) -> None:
    """One saved conversation: press the title to open it, 🗑 to delete it (after a confirmation)."""
    cid = c["conv_id"]
    left, right = st.columns([5, 2], vertical_alignment="center", gap="small")
    left.button(plain(c["title"]), key=f"conv-{cid}", on_click=open_saved, args=(cid,), use_container_width=True,
                icon=":material/check_circle:" if cid == st.session_state.conv_id else ":material/chat_bubble:",
                help=f"{c['messages'] // 2} question(s)")   # a check marks the conversation on screen (the icon font has no filled variants)
    if right.button(":material/delete:", key=f"cdel-{cid}", help="Delete this conversation", use_container_width=True):
        st.session_state.confirm_conv_rm = cid
    if st.session_state.get("confirm_conv_rm") != cid:
        return
    st.warning("Delete this conversation permanently? It cannot be restored.")
    yes, no = st.columns(2)
    if no.button("Cancel", key=f"cdel-no-{cid}"):
        st.session_state.pop("confirm_conv_rm")
        st.rerun()
    if yes.button("Yes, delete", key=f"cdel-yes-{cid}", type="primary"):
        r = httpx.delete(f"{API}/conversations/{cid}", timeout=30)
        if r.status_code in (204, 404):
            st.session_state.pop("confirm_conv_rm")
            if cid == st.session_state.conv_id:   # the conversation on screen was deleted: start a new one
                start_new()
            st.rerun()
        st.error("The conversation could not be deleted.")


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
st.session_state.doc_count = len(docs)


@st.fragment(run_every=10)
def footer():
    """The document count and spend, refreshed every 10 s; a change made elsewhere (another tab, an upload finishing) reruns the page."""
    now = health()
    if now["documents"] != st.session_state.doc_count:
        st.rerun()
    st.caption(f"{now['documents']} documents · spent \\${now['spent_usd']:.2f} of \\${now['spend_cap_usd']:.0f} cap")   # \$: not maths


with st.sidebar:
    st.header("Settings")
    system = st.radio("System", h["systems"], key="system",
                      format_func=lambda s: {"A": "A · vector only", "B": "B · tree only", "C": "C · routed (Haiku)"}[s])
    st.subheader("PDFs")
    box = st.empty()
    nonce = st.session_state.get("uploader_n", 0)
    f = st.file_uploader("Upload a PDF and ask about it", type=["pdf"], key=f"uploader{nonce}",
                         help="Text PDFs up to 50 MB and 300 pages. It stays in the list until you remove it, and anyone using this app can select or remove it.")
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
                with contextlib.suppress(httpx.HTTPError):   # a failed upload's leftover status file and log
                    httpx.delete(f"{API}/documents/{info['doc_id']}", timeout=30)
    if note := st.session_state.pop("upload_note", None):
        st.warning(note)
    titles = {d["doc_id"]: d["title"] for d in docs}
    removable = {d["doc_id"] for d in docs if d["removable"]}
    st.session_state.pinned = [d for d in st.session_state.get("pinned", []) if d in titles]
    pinned = st.multiselect("Pin documents (optional)", list(titles), key="pinned", format_func=lambda d: titles[d])
    if st.session_state.get("confirm_rm") not in pinned:   # a question left open by changing the selection is dropped
        st.session_state.pop("confirm_rm", None)
    for d in pinned:   # any document is removed from the list itself: select it, press remove, confirm
        if d not in removable:
            st.button(f"🗑 Remove “{titles[d]}”", key=f"rm-{d}", disabled=True, help="Part of the evaluation corpus; it cannot be removed.")
        elif st.session_state.get("confirm_rm") != d:
            if st.button(f"🗑 Remove “{titles[d]}”", key=f"rm-{d}"):
                st.session_state.confirm_rm = d
                st.rerun()
        else:
            st.warning(f"Remove “{titles[d]}” permanently? Its index, PDF and page images are deleted and it cannot be restored.")
            yes, no = st.columns(2)
            if no.button("Cancel", key=f"rm-no-{d}"):
                st.session_state.pop("confirm_rm")
                st.rerun()
            if yes.button("Yes, remove", key=f"rm-yes-{d}", type="primary"):
                r = httpx.delete(f"{API}/documents/{d}", timeout=30)
                if r.status_code in (204, 404):
                    st.session_state.pop("confirm_rm")
                    st.rerun()   # the next run no longer lists it, so it also drops out of the selection
                st.error(r.json().get("detail", "The document could not be removed."))
    footer()
    st.button("New conversation", on_click=start_new)
    st.subheader("Saved conversations", help="Each conversation is saved on the server after its first answer. Anyone using this app can open or delete it.")
    if note := st.session_state.pop("conv_note", None):
        st.warning(note)
    saved = saved_conversations()
    for c in saved:
        conversation_row(c)
    if not saved:
        st.caption("None yet. A conversation is saved after its first answer.")
    elif len(saved) == SHOWN_CONVERSATIONS:
        st.caption(f"Showing the {SHOWN_CONVERSATIONS} most recent.")

st.title("Ask the PDFs")
for i, m in enumerate(st.session_state.messages):
    with st.chat_message(m["role"]):
        st.markdown(m.get("rendered") or m["content"])
        if m.get("result"):
            show_citations(m["result"], key=f"{st.session_state.conv_id}-h{i}")

if q := st.chat_input("Ask about the pinned PDFs, or about the filings if none is pinned"):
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
            st.session_state.messages.append({"role": "assistant", "content": result["answer"],
                                              "rendered": result["rendered"], "result": result})
            save_conversation(st.session_state.system, pinned)
            st.rerun()  # draw the answer once, from history: its citation widgets then keep one identity across reruns
