"""Streamlit chat over the filings, with cited pages and highlighted blocks.

    uv run streamlit run ui/app.py      (expects the API on RAG_API, default http://127.0.0.1:8000)
"""
from __future__ import annotations

import json
import os
import re

import httpx
import streamlit as st

API = os.environ.get("RAG_API", "http://127.0.0.1:8000")
CITE = re.compile(r"<cite[^>]*/?>(</cite>)?")

st.set_page_config(page_title="Filing QA", layout="wide")


@st.cache_data(ttl=60)
def documents():
    return httpx.get(f"{API}/documents", timeout=10).json()


@st.cache_data(ttl=30)
def health():
    return httpx.get(f"{API}/health", timeout=10).json()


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
    seen, uniq = set(), []
    for c in cites:
        k = (c["doc_id"], c["page"], c["block"])
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    with st.expander(f"{len(uniq)} citation(s)", expanded=False):
        for i, c in enumerate(uniq, 1):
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
with st.sidebar:
    st.header("Settings")
    system = st.radio("System", h["systems"], index=h["systems"].index("C"),
                      format_func=lambda s: {"A": "A · vector only", "B": "B · tree only", "C": "C · routed (Haiku)",
                                             "D": "D · routed (Jev)"}[s])
    titles = {d["doc_id"]: d["title"] for d in docs}
    pinned = st.multiselect("Pin documents (optional)", list(titles), format_func=lambda d: titles[d])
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
