"""The two off switches. Each is an environment variable and can also be a row in the table app.settings.

GENERATION_ENABLED     off: the page shows the evidence panel only, no classification and no draft
EXTERNAL_MODEL_CALLS   off: nothing is sent to a model endpoint

A switch is on only when the environment says on and no row says off. A row is how the customer's administrator
turns a feature off without a new deployment:  uv run python -m app.ai switch GENERATION_ENABLED off
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import psycopg

from ..settings import Settings, is_on

SCHEMA_FILE = Path(__file__).with_name("schema.sql")
NAMES = ("GENERATION_ENABLED", "EXTERNAL_MODEL_CALLS")


@dataclass(frozen=True)
class Switches:
    generation: bool
    external: bool

    def off_reason(self) -> str | None:
        if not self.generation:
            return "GENERATION_ENABLED is off"
        if not self.external:
            return "EXTERNAL_MODEL_CALLS is off"
        return None


def migrate(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.commit()


def rows(conn: psycopg.Connection) -> dict[str, str]:
    try:
        return {name: value for name, value in conn.execute("SELECT name, value FROM settings").fetchall()}
    except psycopg.errors.UndefinedTable:  # the table was never created: no row says off
        conn.rollback()
        return {}


def read(conn: psycopg.Connection, cfg: Settings) -> Switches:
    if not (cfg.generation_enabled and cfg.external_model_calls):  # the environment already says off: no row can turn it on
        return Switches(cfg.generation_enabled, cfg.external_model_calls)
    saved = rows(conn)
    return Switches(generation=cfg.generation_enabled and is_on(saved.get("GENERATION_ENABLED", "on")),
                    external=cfg.external_model_calls and is_on(saved.get("EXTERNAL_MODEL_CALLS", "on")))


def set_row(conn: psycopg.Connection, name: str, value: str, actor: str) -> None:
    conn.execute("""INSERT INTO settings (name, value, updated_by) VALUES (%s, %s, %s)
                    ON CONFLICT (name) DO UPDATE SET value = EXCLUDED.value, updated_by = EXCLUDED.updated_by, updated_at = now()""",
                 (name, value, actor))
    conn.commit()


def clear(conn: psycopg.Connection) -> None:
    conn.execute("TRUNCATE settings")
    conn.commit()
