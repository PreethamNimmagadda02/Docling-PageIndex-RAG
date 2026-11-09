"""Single Claude entry point: reply cache (Redis, rag/reply_cache.py), per-call cost/latency log, hard spend cap.

Every model call in the project goes through `acomplete`.
Tests swap the backend with `set_backend(fake)`; a fake receives the request dict and
returns {"content": [...], "stop_reason": str, "usage": {"input_tokens", "output_tokens"}}.
"""
from __future__ import annotations

import asyncio
import contextvars
import hashlib
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import config
from rag import reply_cache

CALL_LOG = config.LOG_DIR / "llm_calls.jsonl"
_lock = threading.Lock()
_spent: float | None = None
_backend: Callable[[dict], Awaitable[dict] | dict] | None = None
_sem: asyncio.Semaphore | None = None
_sem_loop = None
CACHE_READ = True  # eval --no-cache sets False to measure real latency (responses are still written)


_scope: contextvars.ContextVar[dict | None] = contextvars.ContextVar("llm_usage_scope", default=None)


def new_usage_scope() -> dict:
    """Start accumulating nominal cost/tokens of every call in this context (and tasks it spawns)."""
    acc = {"cost": 0.0, "input_tokens": 0, "output_tokens": 0, "calls": 0, "cached_calls": 0, "by_tag": {}}
    _scope.set(acc)
    return acc


class SpendCapExceeded(RuntimeError):
    pass


class LLMUnavailable(RuntimeError):
    pass


@dataclass
class LLMResult:
    text: str
    content: list[dict]
    stop_reason: str
    cost: float
    cached: bool
    tool_calls: list[dict] = field(default_factory=list)
    input_transformations: list[dict] = field(default_factory=list)


def set_backend(fn) -> None:
    """Replace the API with a fake (tests). Pass None to restore the real API."""
    global _backend
    _backend = fn


def price(model: str, input_tokens: int, output_tokens: int, cache_read: int = 0, cache_write: int = 0) -> float:
    """USD; cache reads bill at 0.1x and 5-minute cache writes at 1.25x the input price."""
    pin, pout = config.PRICES.get(model, (4.0, 20.0))  # unknown model: assume the dearest current tier
    return (input_tokens * pin + cache_read * pin * 0.1 + cache_write * pin * 1.25 + output_tokens * pout) / 1e6


def spent() -> float:
    """USD spent on uncached calls so far (from the call log)."""
    global _spent
    with _lock:
        if _spent is None:
            _spent = 0.0
            if CALL_LOG.exists():
                for line in CALL_LOG.open():
                    try:
                        r = json.loads(line)
                    except json.JSONDecodeError:  # torn line from a killed process
                        continue
                    if not r.get("cached") and not r.get("fake"):
                        _spent += r.get("cost", 0.0)
        return _spent or 0.0


def _log(row: dict) -> None:
    global _spent
    config.LOG_DIR.mkdir(exist_ok=True)
    with _lock:
        with CALL_LOG.open("a") as f:
            f.write(json.dumps(row) + "\n")
        if _spent is not None and not row["cached"] and not row.get("fake"):
            _spent += row["cost"]


def _key(req: dict) -> str:
    return hashlib.sha256(json.dumps(req, sort_keys=True, default=str).encode()).hexdigest()


def _cache_put(key: str, resp: dict) -> None:
    reply_cache.cache().put(key, resp)


_client = None


def _real_client():
    global _client
    if _client is None:
        import anthropic

        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise LLMUnavailable("ANTHROPIC_API_KEY is not set: add it to .env (see .env.example)")
        _client = anthropic.AsyncAnthropic(max_retries=6, timeout=120)  # reads ANTHROPIC_BASE_URL itself
    return _client


async def _call_api(req: dict, on_text=None) -> dict:
    if _backend is not None:
        out = _backend(req)
        return await out if isinstance(out, Awaitable) else out
    client = _real_client()
    kwargs = {k: v for k, v in req.items() if v is not None}
    if "betas" in kwargs:  # thinking-binding controls live in the beta namespace
        resp = await client.beta.messages.create(**kwargs)
    elif on_text:
        async with client.messages.stream(**kwargs) as stream:
            async for delta in stream.text_stream:
                on_text(delta)
            resp = await stream.get_final_message()
    else:
        resp = await client.messages.create(**kwargs)
    import anthropic
    if isinstance(resp, anthropic.AsyncStream):
        raise TypeError("unexpected stream")
    out = {"content": [b.model_dump(exclude_none=True) for b in resp.content],
           "stop_reason": resp.stop_reason,
           "usage": {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens,
                     "cache_read": resp.usage.cache_read_input_tokens or 0,
                     "cache_write": resp.usage.cache_creation_input_tokens or 0}}
    if "betas" in kwargs:
        out["input_transformations"] = [t.model_dump(exclude_none=True) for t in (getattr(resp, "input_transformations", None) or [])]
    return out


def _semaphore() -> asyncio.Semaphore:
    global _sem, _sem_loop
    loop = asyncio.get_running_loop()
    if _sem is None or _sem_loop is not loop:
        _sem, _sem_loop = asyncio.Semaphore(8), loop
    return _sem


async def acomplete(messages: list[dict], *, model: str | None = None, system: str | None = None,
                    tools: list[dict] | None = None, max_tokens: int = 2048, effort: str = "low",
                    thinking: str | None = None, tag: str = "",
                    tool_choice: dict | None = None, on_text=None, cache_prompt: bool = False,
                    drop_mismatched_thinking: bool = False) -> LLMResult:
    """One Messages API call. effort: low|medium|high. thinking='disabled' turns thinking off
    (allowed on Haiku 5.5 at effort <= high); None leaves the model's adaptive default."""
    model = model or config.FAST_MODEL
    req: dict[str, Any] = {"model": model, "max_tokens": max_tokens, "messages": messages,
                           "system": system, "tools": tools, "output_config": {"effort": effort},
                           "thinking": {"type": "disabled"} if thinking == "disabled" else None,
                           "tool_choice": tool_choice,
                           "cache_control": {"type": "ephemeral"} if cache_prompt else None}
    if drop_mismatched_thinking and thinking != "disabled":
        # Preserved thinking: if a replayed thinking block fails the conversation-binding check, drop it
        # (and report it in input_transformations) instead of failing the request with a 400.
        req["betas"] = ["thinking-binding-controls-2026-08-01"]
        req["thinking"] = {"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "drop_block"}}
    # Scripted (fake) replies live in their own cache namespace so they can never be replayed to real runs.
    key = _key(req) if _backend is None else _key({**req, "_backend": "fake"})
    t0 = time.time()
    cached = reply_cache.cache().get(key) if CACHE_READ else None
    if cached is None:
        if _backend is None and spent() >= config.SPEND_CAP_USD:
            raise SpendCapExceeded(f"spend cap ${config.SPEND_CAP_USD:.2f} reached (${spent():.2f} spent)")
        async with _semaphore():
            resp = await _call_api(req, on_text)
        _cache_put(key, resp)
        was_cached = False
    else:
        resp, was_cached = cached, True
    latency = time.time() - t0
    u = resp["usage"]
    cost = price(model, u["input_tokens"], u["output_tokens"], u.get("cache_read", 0), u.get("cache_write", 0))
    _log({"ts": time.time(), "tag": tag, "model": model, "input_tokens": u["input_tokens"],
          "cache_read": u.get("cache_read", 0), "cache_write": u.get("cache_write", 0),
          "output_tokens": u["output_tokens"], "cost": cost, "latency": round(latency, 3),
          "cached": was_cached, "fake": _backend is not None,
          "input_transformations": len(resp.get("input_transformations") or [])})
    acc = _scope.get()
    if acc is not None:
        acc["cost"] += cost
        acc["input_tokens"] += u["input_tokens"] + u.get("cache_read", 0) + u.get("cache_write", 0)
        acc["output_tokens"] += u["output_tokens"]
        acc["calls"] += 1
        acc["cached_calls"] += was_cached
        t = tag.split(":")[0]
        acc["by_tag"][t] = acc["by_tag"].get(t, 0.0) + cost
    content = resp["content"]
    text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
    if on_text and (was_cached or _backend is not None):  # real calls already streamed their deltas
        on_text(text)
    return LLMResult(text=text, content=content, stop_reason=resp["stop_reason"], cost=cost, cached=was_cached,
                     tool_calls=[b for b in content if b.get("type") == "tool_use"],
                     input_transformations=resp.get("input_transformations") or [])


def parse_json(text: str) -> Any:
    """The JSON object/array in a model reply (tolerates code fences and prose). A reply holding several JSON values,
    such as an answer followed by a corrected one, gives the last complete one: the model's final word."""
    s = re.sub(r"^```[A-Za-z]*\s*|\s*```$", "", text.strip())
    for opener, closer in (("{", "}"), ("[", "]")):
        i, j = s.find(opener), s.rfind(closer)
        if i != -1 and j > i:
            try:
                return json.loads(s[i:j + 1])
            except json.JSONDecodeError:
                continue
    # Reached only when the spans above fail, so every reply that parsed before parses the same way.
    found, k, dec = [], 0, json.JSONDecoder()
    while (m := re.compile(r"[{\[]").search(s, k)) is not None:
        try:
            value, end = dec.raw_decode(s, m.start())
            found.append(value)
            k = end
        except json.JSONDecodeError:
            k = m.start() + 1
    if found:
        return found[-1]
    raise ValueError(f"no JSON in reply: {text[:200]!r}")


if os.environ.get("RAG_FAKE_LLM") == "1":  # dev/test only: scripted replies, no network, no spend
    from tests.fakes import fake_claude as _fake_claude
    set_backend(_fake_claude())
