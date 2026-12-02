"""Postgres checkpointer for the LangGraph pipeline (decision D19).

Rules:
- One ``PostgresSaver`` per process. It holds one psycopg 3 connection.
- ``setup()`` creates LangGraph's checkpoint tables. Call it once at worker
  startup, never per request or per stage.
- The app's SQLAlchemy URL uses an asyncpg driver name. psycopg needs a plain
  ``postgresql://`` URL, so the driver suffix is removed here.
"""

from __future__ import annotations

import re

_DRIVER_SUFFIX = re.compile(r"^postgresql\+[a-z0-9_]+://")


def to_psycopg_url(url: str) -> str:
    """Convert ``postgresql+asyncpg://...`` to ``postgresql://...``."""
    return _DRIVER_SUFFIX.sub("postgresql://", url, count=1)


def make_postgres_checkpointer(database_url: str):
    """Open the connection, create the tables if needed, and return the saver."""
    import psycopg
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row

    conn = psycopg.connect(
        to_psycopg_url(database_url),
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
    )
    saver = PostgresSaver(conn)
    saver.setup()
    return saver
