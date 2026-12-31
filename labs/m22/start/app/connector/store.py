"""Everything that touches the database. The connection's search_path is the schema `app`, so table names are bare."""
from __future__ import annotations

import json
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

SCHEMA_FILE = Path(__file__).with_name("schema.sql")
TABLES = ("synced_tickets", "sync_state", "sync_runs", "sync_quarantine")
SOURCE = "ticketing"


def connect(dsn: str, schema: str = "app") -> psycopg.Connection:
    """Open a connection whose tables are the ones in `schema`. `pg_temp` gives throw-away tables (tests)."""
    return psycopg.connect(dsn, options=f"-c search_path={schema}", connect_timeout=5)


def migrate(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.commit()


def clear(conn: psycopg.Connection) -> None:
    conn.execute("TRUNCATE " + ", ".join(TABLES) + " RESTART IDENTITY")
    conn.commit()


def save_ticket(conn: psycopg.Connection, rec: dict, run_id: str) -> str:
    """Store one ticket. Returns "inserted", "updated" or "skipped"."""
    row = conn.execute(
        """INSERT INTO synced_tickets (ticket_id, customer_id, category, subject, status, created_at,
                                       source_modified_at, source_ts, run_id)
           VALUES (%(id)s, %(customer)s, %(category)s, %(subject)s, %(status)s, %(created_at)s,
                   %(modified_at)s::timestamptz, %(source_ts)s, %(run_id)s)
           ON CONFLICT (ticket_id) DO UPDATE
              SET customer_id = EXCLUDED.customer_id, category = EXCLUDED.category, subject = EXCLUDED.subject,
                  status = EXCLUDED.status, source_modified_at = EXCLUDED.source_modified_at,
                  source_ts = EXCLUDED.source_ts, synced_at = now(), run_id = EXCLUDED.run_id
            WHERE (synced_tickets.customer_id, synced_tickets.category, synced_tickets.subject, synced_tickets.status)
                  IS DISTINCT FROM (EXCLUDED.customer_id, EXCLUDED.category, EXCLUDED.subject, EXCLUDED.status)
              AND synced_tickets.source_modified_at <= EXCLUDED.source_modified_at
        RETURNING (xmax = 0) AS inserted""",
        {**rec, "source_ts": rec["modified_at"], "run_id": run_id},
    ).fetchone()
    if row is None:
        return "skipped"  # same content already stored, or the stored copy is newer
    return "inserted" if row[0] else "updated"


def confirm_seen(conn: psycopg.Connection, ticket_ids: list[str]) -> None:
    """Module 17: these tickets were read from the source and accepted just now, so their copies are as fresh as the source.

    save_ticket leaves a row alone when its content has not changed, which also leaves synced_at alone. Without this a sync that
    worked would leave an unchanged copy looking as old as before.
    """
    if ticket_ids:
        conn.execute("UPDATE synced_tickets SET synced_at = now() WHERE ticket_id = ANY(%s)", (list(ticket_ids),))


def get_position(conn: psycopg.Connection) -> str | None:
    row = conn.execute("SELECT to_char(last_modified_at AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"') "
                       "FROM sync_state WHERE source = %s", (SOURCE,)).fetchone()
    return row[0] if row else None


def set_position(conn: psycopg.Connection, position: str, run_id: str) -> None:
    conn.execute(
        """INSERT INTO sync_state (source, last_modified_at, run_id) VALUES (%s, %s, %s)
           ON CONFLICT (source) DO UPDATE SET last_modified_at = EXCLUDED.last_modified_at,
                                              run_id = EXCLUDED.run_id, updated_at = now()""",
        (SOURCE, position, run_id),
    )


def quarantine(conn: psycopg.Connection, run_id: str, rec: dict, reason: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO sync_quarantine (run_id, ticket_id, quarantine_reason, detail, raw) VALUES (%s, %s, %s, %s, %s)",
        (run_id, rec.get("id"), reason, detail, Jsonb(rec)),
    )


def save_run(conn: psycopg.Connection, report: dict, started_at: str) -> None:
    conn.execute(
        "INSERT INTO sync_runs (run_id, mode, started_at, finished_at, report) VALUES (%s, %s, %s, %s, %s)",
        (report["run_id"], report["mode"], started_at, report["finished_at"], Jsonb(report)),
    )


def last_report(conn: psycopg.Connection, run_id: str | None = None) -> dict | None:
    row = conn.execute(
        "SELECT report FROM sync_runs " + ("WHERE run_id = %s " if run_id else "") + "ORDER BY finished_at DESC, run_id DESC LIMIT 1",
        (run_id,) if run_id else (),
    ).fetchone()
    return row[0] if row else None


def quarantined(conn: psycopg.Connection, run_id: str | None = None) -> list[dict]:
    """Rows held back: of one run, or of the latest run that held back anything when run_id is None."""
    where = "WHERE run_id = %s" if run_id else "WHERE run_id = (SELECT run_id FROM sync_quarantine ORDER BY id DESC LIMIT 1)"
    cur = conn.execute(f"SELECT ticket_id, quarantine_reason, detail, run_id FROM sync_quarantine {where} ORDER BY id", (run_id,) if run_id else ())
    return [dict(zip(("ticket_id", "reason", "detail", "run_id"), r)) for r in cur.fetchall()]


def count_tickets(conn: psycopg.Connection) -> int:
    return conn.execute("SELECT count(*) FROM synced_tickets").fetchone()[0]
