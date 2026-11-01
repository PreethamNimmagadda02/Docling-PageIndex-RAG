"""Headless UI check (Streamlit AppTest) against a running API. Skipped unless RAG_API is reachable.

    RAG_FAKE_LLM=1 uvicorn api.main:app --port 8765 &   then   RAG_API=http://127.0.0.1:8765 pytest tests/test_ui.py
"""
import os
from pathlib import Path

import httpx
import pytest

API = os.environ.get("RAG_API", "http://127.0.0.1:8765")


def _api_up():
    try:
        return httpx.get(f"{API}/health", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


@pytest.mark.skipif(not _api_up(), reason="API not running")
def test_chat_follow_up_and_citations(monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("RAG_API", API)
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "ui" / "app.py"), default_timeout=180)
    at.run()
    assert not at.exception
    at.sidebar.radio[0].set_value("A")
    at.sidebar.multiselect[0].set_value(["AMD_2022_10K"])
    at.chat_input[0].set_value("What was AMD's total net revenue in 2022?").run()
    assert not at.exception
    assert len(at.session_state.messages) == 2
    first = at.session_state.messages[1]["result"]
    assert first["citations"] and first["citations"][0]["in_context"]
    assert "[1]" in at.session_state.messages[1]["rendered"]
    at.chat_input[0].set_value("and how did that compare with 2021?").run()
    assert not at.exception
    second = at.session_state.messages[3]["result"]
    assert second["standalone_question"] and second["standalone_question"] != "and how did that compare with 2021?"
    # the citation's page image (with highlight) is served
    c = second["citations"][0]
    r = httpx.get(f"{API}/page/{c['doc_id']}/{c['page']}", params={"refs": [c["block"]]}, timeout=30)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
