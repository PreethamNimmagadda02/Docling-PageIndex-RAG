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
