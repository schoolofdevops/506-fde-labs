"""The seeded practice weeks (practice_cases.csv) and the table app.practice_cases. The connection's search_path is the schema `app`."""
from __future__ import annotations

import csv
from pathlib import Path

import psycopg

SCHEMA_FILE = Path(__file__).with_name("schema.sql")
PRACTICE_FILE = Path(__file__).with_name("practice_cases.csv")
TEXT = ("case_id", "category", "level")
COLUMNS = ("case_id", "week", "category", "level", "eligible", "exposed", "used", "as_is", "edited", "rejected", "completed", "minutes", "reopened")


def file_rows() -> list[dict]:
    """The seeded file as rows: whole numbers for every column but the three text ones, `minutes` None for an unfinished case."""
    out = []
    with PRACTICE_FILE.open(newline="", encoding="utf-8") as f:
        for raw in csv.DictReader(f):
            out.append({k: (v if k in TEXT else (int(v) if v != "" else None)) for k, v in raw.items()})
    return out


def present(conn: psycopg.Connection) -> bool:
    return conn.execute("SELECT to_regclass('practice_cases') IS NOT NULL").fetchone()[0]


def migrate(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.commit()


def clear(conn: psycopg.Connection) -> None:
    conn.execute("TRUNCATE practice_cases")
    conn.commit()


def save(conn: psycopg.Connection, rows: list[dict]) -> None:
    with conn.cursor() as cur:
        cur.executemany(f"INSERT INTO practice_cases ({', '.join(COLUMNS)}) VALUES ({', '.join(['%s'] * len(COLUMNS))})",
                        [tuple(r[c] for c in COLUMNS) for r in rows])
    conn.commit()


def rows(conn: psycopg.Connection) -> list[dict]:
    cur = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM practice_cases ORDER BY case_id")
    return [dict(zip(COLUMNS, r)) for r in cur.fetchall()]
