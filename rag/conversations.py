"""Saved conversations: one Postgres row per conversation, its messages (with their citations) as one JSON document.

A conversation is only ever read and written whole: the UI saves it after every answer, opens it from a list and deletes
it. Everyone who uses the app sees the same list, like the documents.
"""
from __future__ import annotations

import re

from psycopg.types.json import Jsonb

from rag.db import apply_schema, connect

ID_RE = re.compile(r"^[0-9a-f]{32}$")   # made by the UI (uuid4().hex)
MAX_MESSAGES = 200
TITLE_CHARS = 60
_ready = False


def _ensure_table() -> None:
    """The table is created the first time it is needed, so a database made before conversations existed gains it
    without a manual step (the schema is idempotent)."""
    global _ready
    if not _ready:
        apply_schema()
        _ready = True


def title_of(messages: list[dict]) -> str:
    """The first question, on one line and shortened."""
    first = " ".join(next((m["content"] for m in messages if m["role"] == "user"), "").split())
    if not first:
        return "New conversation"
    return first[:TITLE_CHARS].rstrip() + ("…" if len(first) > TITLE_CHARS else "")


def save(conv_id: str, messages: list[dict], system: str, doc_ids: list[str]) -> dict:
    """Create the conversation or replace its contents; returns what the list shows for it."""
    _ensure_table()
    title = title_of(messages)
    with connect() as conn:
        conn.execute(
            "INSERT INTO conversations (conv_id, title, system, doc_ids, messages) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT (conv_id) DO UPDATE SET title = EXCLUDED.title, system = EXCLUDED.system, "
            "doc_ids = EXCLUDED.doc_ids, messages = EXCLUDED.messages, updated_at = now()",
            (conv_id, title, system, doc_ids, Jsonb(messages)))
    return {"conv_id": conv_id, "title": title}


def listing(limit: int = 50) -> list[dict]:
    """The most recently changed conversations first, without their messages."""
    _ensure_table()
    with connect() as conn:
        rows = conn.execute("SELECT conv_id, title, jsonb_array_length(messages), updated_at FROM conversations "
                            "ORDER BY updated_at DESC, conv_id LIMIT %s", (limit,)).fetchall()
    return [{"conv_id": c, "title": t, "messages": n, "updated_at": u.isoformat()} for c, t, n, u in rows]


def get(conv_id: str) -> dict | None:
    _ensure_table()
    with connect() as conn:
        row = conn.execute("SELECT title, system, doc_ids, messages, updated_at FROM conversations WHERE conv_id = %s",
                           (conv_id,)).fetchone()
    if row is None:
        return None
    title, system, doc_ids, messages, updated = row
    return {"conv_id": conv_id, "title": title, "system": system, "doc_ids": doc_ids, "messages": messages,
            "updated_at": updated.isoformat()}


def delete(conv_id: str) -> bool:
    """False when there was no such conversation."""
    _ensure_table()
    with connect() as conn:
        return conn.execute("DELETE FROM conversations WHERE conv_id = %s", (conv_id,)).rowcount > 0
