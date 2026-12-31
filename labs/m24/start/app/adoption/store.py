"""The recorded observation and the table app.session_events. The connection's search_path is the schema `app`."""
from __future__ import annotations

import json
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

SCHEMA_FILE = Path(__file__).with_name("schema.sql")
OBSERVATION_FILE = Path(__file__).with_name("sessions.json")


def observation() -> dict:
    """The recorded observation as written by the observer, with every event turned into a dict {t_s, event, **extra}."""
    raw = json.loads(OBSERVATION_FILE.read_text(encoding="utf-8"))
    for s in raw["sessions"]:
        s["events"] = [{"t_s": e[0], "event": e[1], **(e[2] if len(e) > 2 else {})} for e in s["events"]]
    return raw


def present(conn: psycopg.Connection) -> bool:
    return conn.execute("SELECT to_regclass('session_events') IS NOT NULL").fetchone()[0]


def migrate(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.commit()


def clear(conn: psycopg.Connection) -> None:
    conn.execute("TRUNCATE session_events RESTART IDENTITY")
    conn.commit()


def save(conn: psycopg.Connection, analyst: str, ticket_id: str, events: list[dict]) -> None:
    session = f"{analyst}:{ticket_id}"
    for seq, e in enumerate(events):
        extra = {k: v for k, v in e.items() if k not in ("t_s", "event")}
        conn.execute("INSERT INTO session_events (session, analyst, ticket_id, seq, t_s, event, detail) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                     (session, analyst, ticket_id, seq, e["t_s"], e["event"], Jsonb(extra)))
    conn.commit()


def sessions(conn: psycopg.Connection) -> list[dict]:
    """The stored sessions in the order they were loaded: {analyst, ticket, events}."""
    out: dict[str, dict] = {}
    for session, analyst, ticket_id, t_s, event, detail in conn.execute(
            "SELECT session, analyst, ticket_id, t_s, event, detail FROM session_events ORDER BY id").fetchall():
        s = out.setdefault(session, {"analyst": analyst, "ticket": ticket_id, "events": []})
        s["events"].append({"t_s": t_s, "event": event, **detail})
    return list(out.values())
