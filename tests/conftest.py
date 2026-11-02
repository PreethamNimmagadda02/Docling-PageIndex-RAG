import pytest

import config
from rag import llm, reply_cache, storage


@pytest.fixture
def isolated_llm(tmp_path, monkeypatch):
    """Fresh call log, cache and spend total; restores the real backend afterwards."""
    monkeypatch.setattr(llm, "CALL_LOG", tmp_path / "calls.jsonl")
    monkeypatch.setattr(llm, "_spent", None)
    yield
    llm.set_backend(None)


@pytest.fixture
def local_store(tmp_path, monkeypatch):
    """A temporary folder as the object store, so a test never touches MinIO or the real data."""
    monkeypatch.setattr(config, "STORAGE", "local")
    monkeypatch.setattr(config, "LOCAL_STORE_DIR", tmp_path / "store")
    storage.reset()
    yield storage.store()
    storage.reset()


@pytest.fixture(autouse=True)
def private_reply_cache(tmp_path, monkeypatch):
    """Every test gets its own empty file cache, so none reads or fills the real Redis cache."""
    monkeypatch.setattr(config, "CACHE_BACKEND", "file")
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache-root")
    reply_cache.reset()
    yield
    reply_cache.reset()
