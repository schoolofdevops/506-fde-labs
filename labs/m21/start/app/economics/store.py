"""Reading what the application recorded, for the business case. Read only: this module writes nothing and adds no table."""
from __future__ import annotations

import psycopg

from ..adoption import store as adoption_store
from ..connector import store as ticket_store
from ..metrics import store as practice_store
from ..metrics.__main__ import facts
from ..settings import Settings
from . import measured


def connect(cfg: Settings):
    """A connection, or None when the database is not reachable (the business case still works from the file alone)."""
    try:
        return ticket_store.connect(cfg.db_dsn)
    except psycopg.Error:
        return None


def recorded(cfg: Settings) -> dict | None:
    """{"observation": ..., "practice": ...} from what `metrics load` stored, or None when the database or the data is not there."""
    conn = connect(cfg)
    if conn is None:
        return None
    try:
        if not (adoption_store.present(conn) and practice_store.present(conn)):
            return None
        found = adoption_store.sessions(conn)
        rows = practice_store.rows(conn)
        if not found or not rows:
            return None
        f = facts(conn, cfg)
        if f is None:
            return None
        analysts = list(dict.fromkeys(s["analyst"] for s in found))
        calls = conn.execute("SELECT coalesce(sum(calls), 0) FROM release_runs WHERE mode = 'served' AND actor = ANY(%s) AND correlation_id LIKE 'adopt-%%'",
                             (analysts,)).fetchone()[0]
    finally:
        conn.close()
    return {"observation": measured.observation_figures(f, int(calls)), "practice": measured.practice_figures(rows)}
