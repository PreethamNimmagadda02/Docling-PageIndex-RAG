import pytest

from rag import llm


@pytest.fixture
def isolated_llm(tmp_path, monkeypatch):
    """Fresh call log, cache and spend total; restores the real backend afterwards."""
    monkeypatch.setattr(llm, "CALL_LOG", tmp_path / "calls.jsonl")
    monkeypatch.setattr(llm, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(llm, "_spent", None)
    yield
    llm.set_backend(None)
