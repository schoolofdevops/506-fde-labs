"""How old the saved copies are, in whole minutes, read from the database's own clock, so the page and the commands agree."""
from __future__ import annotations

import psycopg

from ..observe.rules import STALE_AFTER_MINUTES

MINUTES = "floor(extract(epoch FROM (now() - {col})) / 60)::int"


def copy_minutes(conn: psycopg.Connection, ticket_id: str) -> int | None:
    """The age of one ticket's saved copy, or None when the ticket was never synced."""
    row = conn.execute(f"SELECT {MINUTES.format(col='synced_at')} FROM synced_tickets WHERE ticket_id = %s", (ticket_id,)).fetchone()
    return row[0] if row else None


def oldest_minutes(conn: psycopg.Connection) -> int | None:
    """The age of the oldest saved copy, or None when nothing is synced."""
    row = conn.execute(f"SELECT {MINUTES.format(col='min(synced_at)')} FROM synced_tickets").fetchone()
    return row[0] if row and row[0] is not None else None


def set_back(conn: psycopg.Connection, hours: int) -> int:
    """Lab only: pretend the last good sync was `hours` ago, for every saved copy. Returns how many copies were changed."""
    n = conn.execute("UPDATE synced_tickets SET synced_at = now() - make_interval(hours => %s)", (hours,)).rowcount
    conn.commit()
    return n


def health_body(connect, limit: int | None) -> dict:
    """The answer of /health when it also asks about the data. A database that cannot be read counts as no copy to measure."""
    from .health import verdict  # imported here so a learner's edit is picked up by the reloading page
    limit = limit if limit is not None else STALE_AFTER_MINUTES
    oldest = None
    try:
        conn = connect()
        try:
            oldest = oldest_minutes(conn)
        finally:
            conn.close()
    except psycopg.Error:
        pass
    return {"status": verdict(oldest, limit), "service": "app", "oldest_copy_minutes": oldest, "limit_minutes": limit}
