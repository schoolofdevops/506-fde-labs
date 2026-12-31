"""Everything the evidence panel reads or writes in the database. The connection's search_path is the schema `app`."""
from __future__ import annotations

from pathlib import Path

import psycopg

from . import seed

SCHEMA_FILE = Path(__file__).with_name("schema.sql")
TABLES = ("entitlements", "documents", "resolutions", "ticket_notes", "usage_events")


def migrate(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.commit()


def load_seed(conn: psycopg.Connection) -> None:
    """Load the synthetic plans, articles and past resolutions. Safe to repeat: it replaces what is there."""
    conn.execute("TRUNCATE entitlements, documents, resolutions")
    for e in seed.ENTITLEMENTS:
        conn.execute("INSERT INTO entitlements VALUES (%(customer_id)s, %(plan)s, %(seats)s, %(support_tier)s, "
                     "%(export_limit_per_day)s, %(valid_from)s, %(valid_to)s)", e)
    for d in seed.DOCUMENTS:
        conn.execute("INSERT INTO documents (doc_id, version, title, category, keywords, summary, effective_date, authority, source_url, topic, audience) "
                     "VALUES (%(doc_id)s, %(version)s, %(title)s, %(category)s, %(keywords)s, %(summary)s, %(effective_date)s, "
                     "%(authority)s, %(source_url)s, %(topic)s, %(audience)s)", d)
    for r in seed.RESOLUTIONS:
        conn.execute("INSERT INTO resolutions VALUES (%(ticket_id)s, %(category)s, %(topic)s, %(keywords)s, %(subject)s, "
                     "%(summary)s, %(resolved_on)s)", r)
    conn.commit()


def reset(conn: psycopg.Connection) -> None:
    """Empty the notes and the usage events (the plans and articles stay)."""
    conn.execute("TRUNCATE ticket_notes, usage_events RESTART IDENTITY")
    conn.commit()


def _rows(cur) -> list[dict]:
    names = [c.name for c in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def ticket(conn: psycopg.Connection, ticket_id: str) -> dict | None:
    """The ticket as the connector stored it (module 8). None when it was never synced."""
    rows = _rows(conn.execute("SELECT ticket_id, customer_id, category, subject, status, created_at, source_modified_at "
                              "FROM synced_tickets WHERE ticket_id = %s", (ticket_id,)))
    return rows[0] if rows else None


def entitlement(conn: psycopg.Connection, customer_id: str) -> dict | None:
    rows = _rows(conn.execute("SELECT * FROM entitlements WHERE customer_id = %s", (customer_id,)))
    return rows[0] if rows else None


def documents(conn: psycopg.Connection, audiences: tuple[str, ...] = ("all",)) -> list[dict]:
    """The articles the caller may be shown. The filter is in the query, so a restricted article is never even loaded for an analyst."""
    return _rows(conn.execute("SELECT * FROM documents WHERE audience = ANY(%s) ORDER BY doc_id, version", (list(audiences),)))


def resolutions(conn: psycopg.Connection) -> list[dict]:
    return _rows(conn.execute("SELECT * FROM resolutions ORDER BY ticket_id"))


def get_note(conn: psycopg.Connection, ticket_id: str) -> dict | None:
    rows = _rows(conn.execute("SELECT ticket_id, body, updated_by, tenant, updated_at FROM ticket_notes WHERE ticket_id = %s", (ticket_id,)))
    return rows[0] if rows else None


def save_note(conn: psycopg.Connection, ticket_id: str, body: str, user: str, tenant: str) -> None:
    conn.execute(
        """INSERT INTO ticket_notes (ticket_id, body, updated_by, tenant) VALUES (%s, %s, %s, %s)
           ON CONFLICT (ticket_id) DO UPDATE SET body = EXCLUDED.body, updated_by = EXCLUDED.updated_by,
                                                 tenant = EXCLUDED.tenant, updated_at = now()""",
        (ticket_id, body, user, tenant))
    conn.commit()


def record_event(conn: psycopg.Connection, ticket_id: str, actor: str, event: str, category: str) -> None:
    conn.execute("INSERT INTO usage_events (ticket_id, actor, event, category) VALUES (%s, %s, %s, %s)", (ticket_id, actor, event, category))
    conn.commit()
