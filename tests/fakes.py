"""A scripted stand-in for Claude so the whole pipeline runs without network or spend."""
from __future__ import annotations

import json
import re


def _text(req) -> str:
    m = req["messages"][0]["content"]
    return m if isinstance(m, str) else json.dumps(m)


def _reply(text, stop="end_turn", content=None):
    return {"content": content or [{"type": "text", "text": text}], "stop_reason": stop,
            "usage": {"input_tokens": 100, "output_tokens": 20}}


def _read_page_54():
    """The tree-search agent's first turn: it asks for page 54."""
    return _reply("", stop="tool_use", content=[{"type": "tool_use", "id": "t1", "name": "get_page_content",
                                                 "input": {"pages": "54"}}])


def agent_backend(final_json):
    """A tree-search agent that reads page 54, then ends with `final_json` as its answer."""
    return lambda req: _read_page_54() if len(req["messages"]) == 1 else _reply(final_json)


def node(nid, title, s, e, kids=(), **extra):
    """A section of a document tree, as stored in documents.tree."""
    return {"node_id": nid, "title": title, "start_index": s, "end_index": e, "nodes": list(kids), **extra}


def fake_claude(route_kind="lookup", gate_enough=True):
    def fn(req):
        prompt = _text(req)
        if req.get("tools"):  # tree-search agent
            msgs = req["messages"]
            if len(msgs) == 1:
                return _read_page_54()
            tool_out = msgs[-1]["content"][0]["content"]
            m = re.search(r'<page number="(\d+)">\s*<block id="([^"]+)">', tool_out)
            ev = [{"block": m.group(2), "page": int(m.group(1)), "why": "statement"}] if m else []
            return _reply(json.dumps({"evidence": ev, "missing": ""}))
        if prompt.startswith("Classify the question"):
            return _reply(json.dumps({"kind": route_kind, "confidence": 0.9, "names_section": 0.1, "multi_doc": 0.1}))
        if prompt.startswith("Do these passages"):
            return _reply(json.dumps({"enough": gate_enough, "confidence": 0.9}))
        if prompt.startswith("Rewrite the last user question"):
            return _reply("What was AMD's revenue in 2022?")
        if prompt.startswith("Answer the question"):
            m = re.search(r'<source doc="([^"]+)" page="(\d+)"[^>]*>(?:\s*<note>[^<]*</note>)*\s*<block id="([^"]+)">', prompt)
            if not m:
                return _reply("The evidence does not answer the question.")
            return _reply(f'Revenue is shown in the statement <cite doc="{m.group(1)}" page="{m.group(2)}" block="{m.group(3)}"/>.')
        if prompt.startswith("You grade answers"):
            return _reply(json.dumps({"verdict": "correct", "reason": "fake judge"}))
        if prompt.startswith("Summarize this section") or prompt.startswith("Describe this document"):
            return _reply("Summary of the section.")
        return _reply("ok")
    return fn
