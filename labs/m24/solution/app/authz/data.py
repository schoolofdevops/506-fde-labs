"""The revocation list in the database. The connection's search_path is the schema `app`."""
from __future__ import annotations

from pathlib import Path

import psycopg

HERE = Path(__file__).resolve().parent
SCHEMA_FILE = HERE / "schema.sql"
ACTIONS_SCHEMA = HERE.parent / "actions" / "schema.sql"


def migrate(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.commit()


def create_tables(conn: psycopg.Connection) -> None:
    """Both tables the gate needs (the revocation list and the audit log). For throw-away test databases."""
    conn.execute(ACTIONS_SCHEMA.read_text(encoding="utf-8"))
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.commit()


def seed(conn: psycopg.Connection) -> None:
    """Empty the list and put back the one revoked user the lab uses."""
    conn.execute("TRUNCATE revocations")
    conn.execute("INSERT INTO revocations (user_name, revoked_by, reason) VALUES ('revoked-user', 'kenji', 'left the team on 2026-12-01 (synthetic)')")
    conn.commit()


def is_revoked(conn: psycopg.Connection, user: str) -> bool:
    """Read on every request, so a revocation takes effect at once and not at the next deployment."""
    return conn.execute("SELECT 1 FROM revocations WHERE user_name = %s", (user,)).fetchone() is not None
