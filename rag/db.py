"""Postgres connection helpers (psycopg 3 + pgvector).

connect() lends an open connection and takes it back afterwards, instead of opening a new one for every query: opening
one and registering the pgvector type takes about 27 ms here, a query on an open connection under 1 ms, and answering
a question asks the database about 25 times. A lent connection behaves as a new one did: what the block did is
committed when it ends, or rolled back if it raised. Nothing in the code keeps session state on a connection (no SET,
temporary tables or autocommit), so reusing one cannot carry anything from one block to the next.
"""
from __future__ import annotations

import atexit
import os
import threading
import time
from contextlib import contextmanager

import psycopg
from pgvector.psycopg import register_vector
from psycopg import pq

import config

POOL_IDLE = 8        # open connections kept for reuse; more can be lent at once, and the extra ones are closed on return
CHECK_AFTER_S = 5.0  # a connection idle longer than this is checked before it is lent (the server may have restarted)

_idle: list[tuple[psycopg.Connection, float]] = []   # (connection, when it was returned), the most recent last
_lock = threading.Lock()
_pid = os.getpid()


def _open() -> psycopg.Connection:
    conn = psycopg.connect(config.DB_URL)
    register_vector(conn)
    return conn


def _close(conn: psycopg.Connection) -> None:
    try:
        conn.close()
    except Exception:  # already broken: nothing to give back
        pass


def _borrow() -> psycopg.Connection:
    global _pid
    while True:
        with _lock:
            if _pid != os.getpid():   # a forked child must not share its parent's sockets: start with none
                _idle.clear()
                _pid = os.getpid()
            if not _idle:
                break
            conn, returned = _idle.pop()
        if conn.closed or conn.broken:
            continue
        if time.monotonic() - returned <= CHECK_AFTER_S:
            return conn
        try:
            conn.execute("SELECT 1")   # starts the block's transaction; it is committed or rolled back with the block
            return conn
        except psycopg.Error:
            _close(conn)
    return _open()


def _give_back(conn: psycopg.Connection) -> None:
    reusable = (not conn.closed and not conn.broken and not conn.autocommit
                and conn.info.transaction_status == pq.TransactionStatus.IDLE)
    if reusable:
        with _lock:
            if _pid == os.getpid() and len(_idle) < POOL_IDLE:
                _idle.append((conn, time.monotonic()))
                return
    _close(conn)


@contextmanager
def connect():
    conn = _borrow()
    committed = False
    try:
        yield conn
        if not conn.closed:   # a block may close its connection, as it could before
            conn.commit()
        committed = True
    finally:
        if not committed and not conn.closed:
            try:
                conn.rollback()
            except psycopg.Error:
                pass   # broken: _give_back closes it
        _give_back(conn)


def close_idle() -> None:
    """Close the connections kept for reuse (at shutdown; tests use it to start from none)."""
    with _lock:
        idle = [conn for conn, _ in _idle] if _pid == os.getpid() else []
        _idle.clear()
    for conn in idle:
        _close(conn)


atexit.register(close_idle)


def apply_schema() -> None:
    with psycopg.connect(config.DB_URL, autocommit=True) as conn:
        conn.execute((config.ROOT / "db" / "schema.sql").read_bytes())
