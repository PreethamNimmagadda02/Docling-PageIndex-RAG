"""Postgres connection helpers (psycopg 3 + pgvector)."""
from __future__ import annotations

from contextlib import contextmanager

import psycopg
from pgvector.psycopg import register_vector

import config


@contextmanager
def connect():
    with psycopg.connect(config.DB_URL) as conn:
        register_vector(conn)
        yield conn


def apply_schema() -> None:
    with psycopg.connect(config.DB_URL, autocommit=True) as conn:
        conn.execute((config.ROOT / "db" / "schema.sql").read_bytes())
