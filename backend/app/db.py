"""Postgres connection pool and table setup."""
import os
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA = Path(__file__).with_name("schema.sql")

_pool: ConnectionPool | None = None


def init_db() -> None:
    """Create any missing tables, then open the pool."""
    global _pool
    url = os.environ["DATABASE_URL"]
    with psycopg.connect(url, connect_timeout=5) as conn:
        # Two copies of the app may start together: let one finish first.
        conn.execute("SELECT pg_advisory_xact_lock(4242)")
        conn.execute(SCHEMA.read_text(encoding="utf-8"))
    _pool = ConnectionPool(
        url,
        min_size=1,
        max_size=10,
        kwargs={"row_factory": dict_row},
        configure=register_vector,
        open=True,
    )


def close_db() -> None:
    global _pool
    if _pool:
        _pool.close()
        _pool = None


def connect():
    """Use as `with connect() as conn:`. Commits at the end, rolls back on error."""
    if _pool is None:
        raise RuntimeError("init_db() has not been called")
    return _pool.connection()
