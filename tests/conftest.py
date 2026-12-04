import os

import pytest

os.environ.setdefault("PRELOAD_MODELS", "0")   # the API's tests do not load the models at start (tests/test_warm_up.py does)

import config  # noqa: E402
from rag import llm, reply_cache, storage


@pytest.fixture
def local_store(tmp_path, monkeypatch):
    """A temporary folder as the object store, so a test never touches MinIO or the real data."""
    monkeypatch.setattr(config, "STORAGE", "local")
    monkeypatch.setattr(config, "LOCAL_STORE_DIR", tmp_path / "store")
    storage.reset()
    yield storage.store()
    storage.reset()


@pytest.fixture(scope="module")
def client():
    """The API on the real database (its startup applies the schema). tests/test_upload.py has its own, sandboxed one."""
    from fastapi.testclient import TestClient

    import api.main as main
    with TestClient(main.app) as c:
        yield c


TABLES = ("chunks", "blocks", "pages", "documents")


@pytest.fixture
def scratch_docs():
    """Documents a test adds to the real database. The live stack also holds real user documents, so a test only ever
    reads, lists or removes documents made here: every id starts with `zz_test_` and the clean-up deletes exactly the ids
    this fixture created, whatever else is stored. `add(title, text=None, age=0)` returns the new doc_id (`age` is how
    many seconds ago it was created); `rows(doc_id)` counts its rows per table."""
    import types
    import uuid

    import numpy as np

    from psycopg import sql

    from rag.db import connect

    made: list[str] = []

    def add(title="Scratch document", *, text=None, age=0, pages=1) -> str:
        from ingest.chunk_embed import embed_passages
        doc_id = f"zz_test_{uuid.uuid4().hex[:12]}"
        emb = embed_passages([text])[0] if text else np.eye(384, dtype=np.float32)[0]
        with connect() as conn:
            conn.execute("INSERT INTO documents (doc_id, title, s3_key, num_pages, description, tree, created_at) "
                         "VALUES (%s,%s,%s,%s,%s,'[]', now() - make_interval(secs => %s))",
                         (doc_id, title, f"pdfs/{doc_id}.pdf", pages, f"About {title}", age))
            made.append(doc_id)
            conn.execute("INSERT INTO pages (doc_id, page_no, markdown) VALUES (%s, 1, %s)", (doc_id, text or "page"))
            conn.execute("INSERT INTO blocks (doc_id, ref, page_no, bbox) VALUES (%s, '#/texts/0', 1, %s)",
                         (doc_id, [0.0, 0.0, 1.0, 1.0]))
            conn.execute("INSERT INTO chunks (doc_id, node_id, pages, text, embedding) VALUES (%s,'0001',%s,%s,%s)",
                         (doc_id, [1], text or "page", emb))
        return doc_id

    def rows(doc_id: str) -> dict[str, int]:
        def count(conn, table: str) -> int:
            row = conn.execute(sql.SQL("SELECT count(*) FROM {} WHERE doc_id = %s").format(sql.Identifier(table)), (doc_id,)).fetchone()
            return row[0] if row else 0
        with connect() as conn:
            return {t: count(conn, t) for t in TABLES}

    yield types.SimpleNamespace(add=add, rows=rows)
    if made:
        with connect() as conn:
            for t in TABLES:
                conn.execute(sql.SQL("DELETE FROM {} WHERE doc_id = ANY(%s)").format(sql.Identifier(t)), (made,))


@pytest.fixture(autouse=True)
def isolated_llm(request, tmp_path, monkeypatch):
    """Every test gets an empty private file cache (none reads or fills the real Redis cache), a fresh call log and
    spend total, and the real backend back afterwards. Tests marked `llm` use the real API, so their spend stays in
    the real call log."""
    monkeypatch.setattr(config, "CACHE_BACKEND", "file")
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache-root")
    reply_cache.reset()
    if not request.node.get_closest_marker("llm"):
        monkeypatch.setattr(llm, "CALL_LOG", tmp_path / "calls.jsonl")
        monkeypatch.setattr(llm, "_spent", None)
    yield
    llm.set_backend(None)
    reply_cache.reset()
