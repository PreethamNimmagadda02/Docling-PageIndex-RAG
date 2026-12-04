"""The API loads the embedding and rerank models in the background when it starts (PRELOAD_MODELS), so the first question
does not wait for them. The models are faked here; the API runs on the real database, as in tests/test_web.py."""
import logging
import threading

import pytest
from fastapi.testclient import TestClient

import api.main as main
import config
from rag import pipeline

pytestmark = pytest.mark.db


def test_the_models_load_in_the_background_without_holding_up_the_start(monkeypatch):
    started, release = threading.Event(), threading.Event()

    def slow_warm_up():
        started.set()
        release.wait(10)

    monkeypatch.setattr(config, "PRELOAD_MODELS", True)
    monkeypatch.setattr(pipeline, "warm_up", slow_warm_up)
    with TestClient(main.app) as c:
        assert started.wait(5)
        assert c.get("/health").status_code == 200 and not release.is_set()   # answered while the models still load
        release.set()


def test_no_loading_at_start_when_it_is_switched_off(monkeypatch):
    calls = []
    monkeypatch.setattr(config, "PRELOAD_MODELS", False)
    monkeypatch.setattr(pipeline, "warm_up", lambda: calls.append(1))
    with TestClient(main.app) as c:
        assert c.get("/health").status_code == 200
        assert c.app.state.warm_up is None   # type: ignore[attr-defined]
    assert calls == []


def test_a_failed_warm_up_is_logged_and_the_api_still_starts(monkeypatch, caplog):
    def broken():
        raise OSError("model files are missing")

    monkeypatch.setattr(config, "PRELOAD_MODELS", True)
    monkeypatch.setattr(pipeline, "warm_up", broken)
    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        with TestClient(main.app) as c:
            assert c.get("/health").status_code == 200
            c.app.state.warm_up  # type: ignore[attr-defined]
        main._warm_up()   # the same, run directly so the record is certainly there
    assert any("model files are missing" in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("rerank", [True, False])
def test_warm_up_loads_each_model_under_the_pipelines_lock(monkeypatch, rerank):
    """Under the lock every question uses, so a question that comes during the warm-up waits instead of loading a copy."""
    import ingest.chunk_embed as ce
    import rag.retrieval.rerank as rr
    used = []

    class FakeCrossEncoder:
        def predict(self, pairs, **_):
            used.append(("rerank", pipeline._model_lock.locked()))
            return [0.0] * len(pairs)

    monkeypatch.setattr(ce, "embed_query", lambda text: used.append(("embed", pipeline._model_lock.locked())))
    monkeypatch.setattr(rr, "_model", FakeCrossEncoder)
    monkeypatch.setattr(config, "RERANK", rerank)
    pipeline.warm_up()
    assert used == ([("embed", True), ("rerank", True)] if rerank else [("embed", True)])
