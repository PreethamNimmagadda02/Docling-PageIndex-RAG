"""Saved conversations: one Postgres row per conversation, its messages (with their citations) as one JSON document.

A conversation is only ever read and written whole: the UI saves it after every answer, opens it from a list, renames
and deletes it. Everyone who uses the app sees the same list, like the documents.

Its name starts as the first question, shortened. When it is first saved with an answer, Haiku names it in a few words
(suggest_name); the user can rename it. Either way it is then `named`, and saving it again keeps that name.
"""
from __future__ import annotations

import asyncio
import re

import anthropic
from psycopg.types.json import Jsonb

from rag import llm
from rag.db import connect

ID_RE = re.compile(r"^[0-9a-f]{32}$")   # made by the UI (uuid4().hex)
MAX_MESSAGES = 200
TITLE_CHARS = 60      # a title made from the first question, or by Haiku
TITLE_MAX = 80        # a name the user types
NAME_TIMEOUT_S = 8    # saving waits this long for a name at most

NAME_PROMPT = """Name this chat for a list of saved chats: 2 to 6 words that say what it is about, the way a person
would name a file ("Nike fiscal 2023 revenue", "TCP connection states", "Intern role requirements").
Sentence case, no quotes, no final punctuation. Reply with the name only.

{docs}Question: {question}
Start of the answer: {answer}"""
CITES = re.compile(r"<cite\b[^>]*?/?>(?:</cite>)?|\[\d{1,3}\]")


def title_of(messages: list[dict]) -> str:
    """The first question, on one line and shortened."""
    first = " ".join(next((m["content"] for m in messages if m["role"] == "user"), "").split())
    if not first:
        return "New conversation"
    return first[:TITLE_CHARS].rstrip() + ("…" if len(first) > TITLE_CHARS else "")


def clean_name(text: str) -> str | None:
    """Haiku's reply as a name: its first line without quotes, a "Name:" label or final punctuation; None if unusable."""
    line = next((s for s in text.splitlines() if s.strip()), "")
    line = re.sub(r"^\s*(?:chat\s+)?(?:name|title)\s*:\s*", "", line, flags=re.I)
    line = " ".join(line.strip().strip("\"'“”‘’`*#").split()).rstrip(".!?:;,").strip()
    return line if 0 < len(line) <= TITLE_CHARS else None


def _doc_titles(doc_ids: list[str]) -> list[str]:
    if not doc_ids:
        return []
    with connect() as conn:
        return [t for (t,) in conn.execute("SELECT title FROM documents WHERE doc_id = ANY(%s) ORDER BY title LIMIT 5",
                                           (doc_ids,)).fetchall()]


async def suggest_name(messages: list[dict], doc_ids: list[str]) -> str | None:
    """A few words naming the conversation, from its first question and answer and the pinned documents (one Haiku
    call). None before there is an answer, or when the call fails (the spend cap, the API, a slow reply): the first
    question stays the name and the next save tries again."""
    question = next((m["content"] for m in messages if m["role"] == "user"), "")
    answer = next((m["content"] for m in messages if m["role"] == "assistant"), "")
    if not question.strip() or not answer.strip():
        return None
    titles = await asyncio.to_thread(_doc_titles, doc_ids)
    prompt = NAME_PROMPT.format(docs=f"Documents: {'; '.join(titles)}\n" if titles else "",
                                question=" ".join(question.split())[:500],
                                answer=" ".join(CITES.sub("", answer).split())[:500])
    try:
        r = await asyncio.wait_for(llm.acomplete([{"role": "user", "content": prompt}], max_tokens=30,
                                                 thinking="disabled", tag="chat_name"), NAME_TIMEOUT_S)
    except (llm.SpendCapExceeded, llm.LLMUnavailable, anthropic.APIError, TimeoutError):
        return None
    return clean_name(r.text)


def is_named(conv_id: str) -> bool:
    with connect() as conn:
        row = conn.execute("SELECT named FROM conversations WHERE conv_id = %s", (conv_id,)).fetchone()
    return bool(row and row[0])


def save(conv_id: str, messages: list[dict], system: str, doc_ids: list[str], name: str | None = None) -> dict:
    """Create the conversation or replace its contents; returns what the list shows for it. `name` (suggest_name's)
    replaces the first question as its title; a conversation already named, by Haiku or by the user, keeps its name."""
    title, named = (name, True) if name else (title_of(messages), False)
    with connect() as conn:
        (title,) = conn.execute(
            "INSERT INTO conversations (conv_id, title, named, system, doc_ids, messages) VALUES (%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (conv_id) DO UPDATE SET "
            "title = CASE WHEN conversations.named THEN conversations.title ELSE EXCLUDED.title END, "
            "named = conversations.named OR EXCLUDED.named, system = EXCLUDED.system, doc_ids = EXCLUDED.doc_ids, "
            "messages = EXCLUDED.messages, updated_at = now() RETURNING title",
            (conv_id, title, named, system, doc_ids, Jsonb(messages))).fetchone()
    return {"conv_id": conv_id, "title": title}


def rename(conv_id: str, title: str) -> dict | None:
    """Give a conversation the user's own name, kept from then on. It stays where it is in the list (the date is not
    touched). None when there is no such conversation."""
    with connect() as conn:
        row = conn.execute("UPDATE conversations SET title = %s, named = true WHERE conv_id = %s RETURNING conv_id",
                           (title, conv_id)).fetchone()
    return {"conv_id": conv_id, "title": title} if row else None


def listing(limit: int = 50) -> list[dict]:
    """The most recently changed conversations first, without their messages."""
    with connect() as conn:
        rows = conn.execute("SELECT conv_id, title, jsonb_array_length(messages), updated_at FROM conversations "
                            "ORDER BY updated_at DESC, conv_id LIMIT %s", (limit,)).fetchall()
    return [{"conv_id": c, "title": t, "messages": n, "updated_at": u.isoformat()} for c, t, n, u in rows]


def get(conv_id: str) -> dict | None:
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
    with connect() as conn:
        return conn.execute("DELETE FROM conversations WHERE conv_id = %s", (conv_id,)).rowcount > 0
