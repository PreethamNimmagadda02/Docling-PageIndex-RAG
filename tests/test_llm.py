"""LLM wrapper: cache, cost log, spend cap, JSON parsing (fake backend; no network)."""
import asyncio

import pytest

import config
from rag import llm
from tests.fakes import _reply


def complete(messages, **kw):
    return asyncio.run(llm.acomplete(messages, **kw))


def test_cache_and_cost_log():
    calls = []

    def fake(req):
        calls.append(req)
        return {**_reply("hi"), "usage": {"input_tokens": 1_000_000, "output_tokens": 0}}

    llm.set_backend(fake)
    r1 = complete([{"role": "user", "content": "x"}], model="claude-haiku-5-5")
    r2 = complete([{"role": "user", "content": "x"}], model="claude-haiku-5-5")
    assert r1.text == r2.text == "hi" and len(calls) == 1
    assert not r1.cached and r2.cached
    assert r1.cost == pytest.approx(0.10)
    assert llm.CALL_LOG.read_text().count("\n") == 2


def test_spend_cap_blocks_uncached_calls(monkeypatch):
    monkeypatch.setattr(llm, "_spent", config.SPEND_CAP_USD + 1)
    with pytest.raises(llm.SpendCapExceeded):
        complete([{"role": "user", "content": "never sent"}])


def test_parse_json_tolerates_fences():
    assert llm.parse_json('```json\n{"kind": "lookup", "confidence": 0.9}\n```') == {"kind": "lookup", "confidence": 0.9}
    assert llm.parse_json('Sure: {"a": 1} done') == {"a": 1}
    assert llm.parse_json('```json{"a": 1}```') == {"a": 1}


def test_parse_json_takes_the_corrected_value():
    # A real document-selector reply: an answer, a note, then a corrected answer. It used to fail to parse.
    reply = ('{"doc_ids": ["ADOBE_2022_10K", "ADOBE_2021_10K"], "confidence": 0.5}\n\nNote: No Adobe 2021 10-K appears '
             'in provided filing list, so only ADOBE_2022_10K actually available. corrected answer is:\n\n'
             '{"doc_ids": ["ADOBE_2022_10K"], "confidence": 0.7}')
    assert llm.parse_json(reply) == {"doc_ids": ["ADOBE_2022_10K"], "confidence": 0.7}
    assert llm.parse_json('{"a": {"b": 2}} then {"a": 3}') == {"a": 3}    # a nested object is not split
    assert llm.parse_json('see [1, 2] and {broken') == [1, 2]
    with pytest.raises(ValueError):
        llm.parse_json("no json {here")


def test_cache_read_and_write_priced():
    # 1M cache-read tokens at 0.1x and 1M cache-write tokens at 1.25x of Haiku's $0.10 input price
    assert llm.price("claude-haiku-5-5", 0, 0, cache_read=1_000_000) == pytest.approx(0.01)
    assert llm.price("claude-haiku-5-5", 0, 0, cache_write=1_000_000) == pytest.approx(0.125)


def test_cache_prompt_sets_top_level_cache_control():
    seen = []
    llm.set_backend(lambda req: seen.append(req) or _reply(""))
    complete([{"role": "user", "content": "x"}], cache_prompt=True)
    assert seen[0]["cache_control"] == {"type": "ephemeral"}


def test_fake_replies_never_served_to_real_backend(monkeypatch):
    """A scripted reply cached under a request must not be replayed once the real API is in use."""
    llm.set_backend(lambda req: _reply("FAKE"))
    msgs = [{"role": "user", "content": "same request"}]
    assert complete(msgs).text == "FAKE"
    llm.set_backend(None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(llm, "_client", None)
    with pytest.raises(llm.LLMUnavailable):
        complete(msgs)


def test_drop_mismatched_thinking_uses_binding_beta():
    seen = []
    llm.set_backend(lambda req: seen.append(req) or {**_reply(""), "input_transformations": [{"type": "thinking_dropped"}]})
    r = complete([{"role": "user", "content": "x"}], drop_mismatched_thinking=True)
    assert seen[0]["betas"] == ["thinking-binding-controls-2026-08-01"]
    assert seen[0]["thinking"] == {"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "drop_block"}}
    assert r.input_transformations == [{"type": "thinking_dropped"}]


# a torn last line (a crash mid-write) must not break spend accounting
def test_torn_log_line_tolerated():
    llm.CALL_LOG.write_text('{"cost": 0.5, "cached": false}\n{"cost": 0.2, "cach')
    assert llm.spent() == pytest.approx(0.5)


# cache reads can be switched off so latency is measured on real calls
def test_cache_read_can_be_disabled(monkeypatch):
    calls = []
    llm.set_backend(lambda req: calls.append(1) or _reply("x"))
    asyncio.run(llm.acomplete([{"role": "user", "content": "same"}]))
    monkeypatch.setattr(llm, "CACHE_READ", False)
    r = asyncio.run(llm.acomplete([{"role": "user", "content": "same"}]))
    assert len(calls) == 2 and not r.cached
