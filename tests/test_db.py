"""Connections lent by rag.db.connect, on the real database: reused, and each block still committed or rolled back on its
own, as with a new connection per block. Writes touch only scratch documents."""
import threading

import psycopg
import pytest

import config
from rag import db

pytestmark = pytest.mark.db


@pytest.fixture(autouse=True)
def fresh_pool():
    """Every test starts with no kept connections and leaves none behind."""
    db.close_idle()
    yield
    db.close_idle()


def value(conn, query: str, *params):
    """The first column of the only row a query returns."""
    row = conn.execute(query, params).fetchone()
    assert row is not None
    return row[0]


def backend(conn) -> int:
    return value(conn, "SELECT pg_backend_pid()")


def category(doc_id: str):
    with psycopg.connect(config.DB_URL) as other:   # a connection of its own, outside the pool
        return value(other, "SELECT category FROM documents WHERE doc_id = %s", doc_id)


def test_a_connection_is_reused_and_still_reads_vectors():
    with db.connect() as conn:
        first = backend(conn)
    with db.connect() as conn:
        assert backend(conn) == first
        assert value(conn, "SELECT '[1,2,3]'::vector").to_list() == [1, 2, 3]   # pgvector stays registered


def test_a_block_is_committed_when_it_ends(scratch_docs):
    doc = scratch_docs.add("Pool commit")
    with db.connect() as conn:
        conn.execute("UPDATE documents SET category = 'Kept' WHERE doc_id = %s", (doc,))
    assert category(doc) == "Kept"


def test_a_block_that_raises_is_rolled_back_and_its_connection_is_still_lent(scratch_docs):
    doc = scratch_docs.add("Pool rollback")
    with pytest.raises(RuntimeError):
        with db.connect() as conn:
            first = backend(conn)
            conn.execute("UPDATE documents SET category = 'Lost' WHERE doc_id = %s", (doc,))
            raise RuntimeError("the block failed")
    assert category(doc) is None
    with db.connect() as conn:
        assert conn.info.transaction_status.name == "IDLE"   # lent with nothing of the failed block left open
        assert backend(conn) == first


def test_a_failed_statement_does_not_spoil_the_next_block():
    with pytest.raises(psycopg.errors.UndefinedTable):
        with db.connect() as conn:
            conn.execute("SELECT * FROM no_such_table_zz")
    with db.connect() as conn:
        assert value(conn, "SELECT 1") == 1


def test_a_connection_the_server_dropped_is_replaced(monkeypatch):
    """After a database restart the kept connections are dead: the next block gets a working one."""
    monkeypatch.setattr(db, "CHECK_AFTER_S", 0.0)   # check every kept connection before lending it
    with db.connect() as conn:
        dead = backend(conn)
    with psycopg.connect(config.DB_URL, autocommit=True) as admin:
        admin.execute("SELECT pg_terminate_backend(%s)", (dead,))
    with db.connect() as conn:
        assert backend(conn) != dead and value(conn, "SELECT 1") == 1


def test_a_block_may_close_its_connection():
    with db.connect() as conn:
        conn.close()
    with db.connect() as conn:
        assert value(conn, "SELECT 1") == 1


def test_blocks_at_the_same_time_get_their_own_connections_and_few_are_kept(monkeypatch):
    monkeypatch.setattr(db, "POOL_IDLE", 2)
    with db.connect() as a, db.connect() as b, db.connect() as c:
        assert len({backend(a), backend(b), backend(c)}) == 3
    assert len(db._idle) == 2


def test_threads_share_the_pool_safely():
    seen, errors = [], []

    def work():
        try:
            for _ in range(20):
                with db.connect() as conn:
                    seen.append(value(conn, "SELECT 1"))
        except Exception as e:   # reported below
            errors.append(e)

    threads = [threading.Thread(target=work) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == [] and seen == [1] * 120
    assert len(db._idle) <= db.POOL_IDLE


def test_a_forked_process_does_not_reuse_the_parents_connections(monkeypatch):
    with db.connect() as conn:
        parents = conn
    monkeypatch.setattr(db.os, "getpid", lambda: -1)   # as if this were a child process
    with db.connect() as conn:
        assert conn is not parents
    monkeypatch.undo()
    parents.close()
