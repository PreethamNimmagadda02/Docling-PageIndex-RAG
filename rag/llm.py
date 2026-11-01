"""Single Claude entry point: disk cache, per-call cost/latency log, hard spend cap.

Every model call in the project goes through `acomplete` (async) or `complete` (sync).
Tests swap the backend with `set_backend(fake)`; a fake receives the request dict and
returns {"content": [...], "stop_reason": str, "usage": {"input_tokens", "output_tokens"}}.
"""
from __future__ import annotations

import asyncio
import contextvars
import hashlib
import json
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import config

CALL_LOG = config.LOG_DIR / "llm_calls.jsonl"
CACHE = config.CACHE_DIR / "llm"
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
    input_tokens: int
    output_tokens: int
    cost: float
    latency: float
    cached: bool
    model: str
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
        return _spent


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


def _cache_get(key: str) -> dict | None:
    p = CACHE / key[:2] / f"{key}.json"
    return json.loads(p.read_text()) if p.exists() else None


def _cache_put(key: str, resp: dict) -> None:
    p = CACHE / key[:2] / f"{key}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(f".{uuid.uuid4().hex}.tmp")  # unique per writer: concurrent puts of one key are safe
    tmp.write_text(json.dumps(resp))
    tmp.replace(p)


_client = None


def _real_client():
    global _client
    if _client is None:
        import os

        import anthropic

        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise LLMUnavailable("ANTHROPIC_API_KEY is not set: add it to .env (see .env.example)")
        _client = anthropic.AsyncAnthropic(base_url=config.ANTHROPIC_BASE_URL, max_retries=6, timeout=120)
    return _client


async def _call_api(req: dict, on_text=None) -> dict:
    if _backend is not None:
        out = _backend(req)
        out = await out if asyncio.iscoroutine(out) else out
        if on_text:
            on_text("".join(b.get("text", "") for b in out["content"] if b.get("type") == "text"))
        return out
    client = _real_client()
    kwargs = {k: v for k, v in req.items() if v is not None}
    if "betas" in kwargs:  # thinking-binding controls live in the beta namespace
        resp = await client.beta.messages.create(**kwargs)
        return {
            "content": [b.model_dump(exclude_none=True) for b in resp.content],
            "stop_reason": resp.stop_reason,
            "usage": {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens,
                      "cache_read": resp.usage.cache_read_input_tokens or 0,
                      "cache_write": resp.usage.cache_creation_input_tokens or 0},
            "input_transformations": [t.model_dump(exclude_none=True) for t in (resp.input_transformations or [])],
        }
    if on_text:
        async with client.messages.stream(**kwargs) as stream:
            async for delta in stream.text_stream:
                on_text(delta)
            resp = await stream.get_final_message()
    else:
        resp = await client.messages.create(**kwargs)
    return {
        "content": [b.model_dump(exclude_none=True) for b in resp.content],
        "stop_reason": resp.stop_reason,
        "usage": {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens,
                  "cache_read": resp.usage.cache_read_input_tokens or 0,
                  "cache_write": resp.usage.cache_creation_input_tokens or 0},
    }


def _semaphore() -> asyncio.Semaphore:
    global _sem, _sem_loop
    loop = asyncio.get_running_loop()
    if _sem is None or _sem_loop is not loop:
        _sem, _sem_loop = asyncio.Semaphore(8), loop
    return _sem


async def acomplete(messages: list[dict], *, model: str | None = None, system: str | None = None,
                    tools: list[dict] | None = None, max_tokens: int = 2048, effort: str = "low",
                    thinking: str | None = None, tag: str = "", use_cache: bool = True,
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
    cached = _cache_get(key) if use_cache and CACHE_READ else None
    if cached is None:
        if _backend is None and spent() >= config.SPEND_CAP_USD:
            raise SpendCapExceeded(f"spend cap ${config.SPEND_CAP_USD:.2f} reached (${spent():.2f} spent)")
        async with _semaphore():
            resp = await _call_api(req, on_text)
        if use_cache:
            _cache_put(key, resp)
        was_cached = False
    else:
        resp, was_cached = cached, True
        if on_text:
            on_text("".join(b.get("text", "") for b in resp["content"] if b.get("type") == "text"))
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
    calls = [b for b in content if b.get("type") == "tool_use"]
    return LLMResult(text=text, content=content, stop_reason=resp["stop_reason"],
                     input_tokens=u["input_tokens"], output_tokens=u["output_tokens"],
                     cost=cost, latency=latency, cached=was_cached, model=model, tool_calls=calls,
                     input_transformations=resp.get("input_transformations") or [])


def complete(messages: list[dict], **kw) -> LLMResult:
    """Sync wrapper for scripts (not for use inside a running event loop)."""
    return asyncio.run(acomplete(messages, **kw))


def parse_json(text: str) -> Any:
    """First JSON object/array in a model reply (tolerates code fences and prose)."""
    s = re.sub(r"^```[A-Za-z]*\s*|\s*```$", "", text.strip())
    for opener, closer in (("{", "}"), ("[", "]")):
        i, j = s.find(opener), s.rfind(closer)
        if i != -1 and j > i:
            try:
                return json.loads(s[i:j + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError(f"no JSON in reply: {text[:200]!r}")


if __import__("os").environ.get("RAG_FAKE_LLM") == "1":  # dev/test only: scripted replies, no network, no spend
    from tests.fakes import fake_claude as _fake_claude
    set_backend(_fake_claude())
