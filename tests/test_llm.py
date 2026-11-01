"""LLM wrapper: cache, cost log, spend cap, JSON parsing (fake backend; no network)."""
import pytest

import config
from rag import llm


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "CALL_LOG", tmp_path / "calls.jsonl")
    monkeypatch.setattr(llm, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(llm, "_spent", None)
    yield
    llm.set_backend(None)


def test_cache_and_cost_log():
    calls = []

    def fake(req):
        calls.append(req)
        return {"content": [{"type": "text", "text": "hi"}], "stop_reason": "end_turn",
                "usage": {"input_tokens": 1_000_000, "output_tokens": 0}}

    llm.set_backend(fake)
    r1 = llm.complete([{"role": "user", "content": "x"}], model="claude-haiku-5-5")
    r2 = llm.complete([{"role": "user", "content": "x"}], model="claude-haiku-5-5")
    assert r1.text == r2.text == "hi" and len(calls) == 1
    assert not r1.cached and r2.cached
    assert r1.cost == pytest.approx(0.10)
    assert llm.CALL_LOG.read_text().count("\n") == 2


def test_spend_cap_blocks_uncached_calls(monkeypatch):
    monkeypatch.setattr(llm, "_spent", config.SPEND_CAP_USD + 1)
    with pytest.raises(llm.SpendCapExceeded):
        llm.complete([{"role": "user", "content": "never sent"}])


def test_parse_json_tolerates_fences():
    assert llm.parse_json('```json\n{"kind": "lookup", "confidence": 0.9}\n```') == {"kind": "lookup", "confidence": 0.9}
    assert llm.parse_json('Sure: {"a": 1} done') == {"a": 1}


def test_cache_read_and_write_priced():
    # 1M cache-read tokens at 0.1x and 1M cache-write tokens at 1.25x of Haiku's $0.10 input price
    assert llm.price("claude-haiku-5-5", 0, 0, cache_read=1_000_000) == pytest.approx(0.01)
    assert llm.price("claude-haiku-5-5", 0, 0, cache_write=1_000_000) == pytest.approx(0.125)


def test_cache_prompt_sets_top_level_cache_control():
    seen = []
    llm.set_backend(lambda req: seen.append(req) or {"content": [], "stop_reason": "end_turn",
                                                       "usage": {"input_tokens": 1, "output_tokens": 1}})
    llm.complete([{"role": "user", "content": "x"}], cache_prompt=True)
    assert seen[0]["cache_control"] == {"type": "ephemeral"}


def test_fake_replies_never_served_to_real_backend(monkeypatch):
    """A scripted reply cached under a request must not be replayed once the real API is in use."""
    llm.set_backend(lambda req: {"content": [{"type": "text", "text": "FAKE"}], "stop_reason": "end_turn",
                                 "usage": {"input_tokens": 1, "output_tokens": 1}})
    msgs = [{"role": "user", "content": "same request"}]
    assert llm.complete(msgs).text == "FAKE"
    llm.set_backend(None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(llm, "_client", None)
    with pytest.raises(llm.LLMUnavailable):
        llm.complete(msgs)


def test_drop_mismatched_thinking_uses_binding_beta():
    seen = []
    llm.set_backend(lambda req: seen.append(req) or {"content": [], "stop_reason": "end_turn",
                                                       "usage": {"input_tokens": 1, "output_tokens": 1},
                                                       "input_transformations": [{"type": "thinking_dropped"}]})
    r = llm.complete([{"role": "user", "content": "x"}], drop_mismatched_thinking=True)
    assert seen[0]["betas"] == ["thinking-binding-controls-2026-08-01"]
    assert seen[0]["thinking"] == {"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "drop_block"}}
    assert r.input_transformations == [{"type": "thinking_dropped"}]


def test_agent_requests_drop_mismatched_thinking():
    import inspect
    from rag.tree import agent
    assert "drop_mismatched_thinking=True" in inspect.getsource(agent.tree_search)
