"""The release state in the database, and the rule for moving to the next stage. The connection's search_path is the schema `app`.

Reading the stage never fails the page: a missing table is `Control(present=False)`, and the caller decides what that means.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import psycopg

from . import rules

SCHEMA_FILE = Path(__file__).with_name("schema.sql")
TABLES = ("release_state", "release_cohort", "release_runs", "release_gates")
WINDOW = 10   # how many of the latest runs the trigger looks at
RUN_FIELDS = ("n", "ts", "mode", "stage", "ticket_id", "actor", "correlation_id", "decision", "reason", "source", "calls",
              "cost_units", "latency_ms", "elapsed_ms", "cited", "given")


@dataclass(frozen=True)
class Control:
    present: bool                         # False when the release tables do not exist
    stage: str = "replay"
    cohort: frozenset[str] = frozenset()


def present(conn: psycopg.Connection) -> bool:
    """Whether the release tables exist. A query that cannot fail, so it never rolls back the caller's transaction."""
    return conn.execute("SELECT to_regclass('release_state') IS NOT NULL").fetchone()[0]


def migrate(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.execute("INSERT INTO release_state (id, stage, changed_by) VALUES (1, 'replay', 'migrate') ON CONFLICT (id) DO NOTHING")
    conn.commit()


def reset(conn: psycopg.Connection) -> None:
    """Back to the start: stage replay, nobody in the group, no runs, no gate records."""
    conn.execute("TRUNCATE release_runs, release_cohort, release_gates")
    conn.execute("UPDATE release_state SET stage = 'replay', changed_by = 'migrate', changed_at = now() WHERE id = 1")
    conn.commit()


def migrate_down(conn: psycopg.Connection) -> None:
    conn.execute("DROP TABLE IF EXISTS release_gates, release_runs, release_cohort, release_state")
    conn.commit()


def round_trip(conn: psycopg.Connection) -> list[str]:
    """Up, down, up again, checking the tables after each step. Raises AssertionError with a sentence when one step is wrong."""
    def tables() -> list[str]:
        return [t for t in TABLES if conn.execute("SELECT to_regclass(%s) IS NOT NULL", (t,)).fetchone()[0]]
    steps = []
    migrate(conn)
    assert len(tables()) == 4 and control(conn).stage == "replay", "after up, the four release tables should exist with stage replay"
    steps.append("up: the four release tables exist, stage replay")
    migrate_down(conn)
    assert tables() == [], "after down, no release table should be left"
    steps.append("down: no release table is left")
    migrate(conn)
    assert len(tables()) == 4 and control(conn).stage == "replay", "after up again, the four release tables should exist with stage replay"
    steps.append("up again: the four release tables exist, stage replay")
    return steps


def control(conn: psycopg.Connection) -> Control:
    if not present(conn):
        return Control(present=False)
    row = conn.execute("SELECT stage FROM release_state WHERE id = 1").fetchone()
    group = frozenset(r[0] for r in conn.execute("SELECT user_name FROM release_cohort").fetchall())
    return Control(True, row[0] if row else "replay", group)


def set_stage(conn: psycopg.Connection, stage: str, who: str) -> None:
    conn.execute("UPDATE release_state SET stage = %s, changed_by = %s, changed_at = now() WHERE id = 1", (stage, who))
    conn.commit()


def add_cohort(conn: psycopg.Connection, user: str, who: str) -> None:
    conn.execute("INSERT INTO release_cohort (user_name, added_by) VALUES (%s, %s) ON CONFLICT (user_name) DO NOTHING", (user, who))
    conn.commit()


def run_fields(a) -> dict:
    """The fields of one assist result (app.ai.assist.Assist) that a stored run keeps."""
    return {"decision": a.decision, "reason": a.reason, "source": a.source, "calls": len(a.calls), "cost_units": a.cost_units,
            "latency_ms": sum(c.latency_ms for c in a.calls), "cited": list(a.draft.citations) if a.draft else [],
            "given": [i["id"] for i in a.ruling.in_use]}


def record_run(conn: psycopg.Connection, *, mode: str, stage: str, ticket_id: str, actor: str, correlation_id: str, decision, reason: str,
               source: str, calls: int, cost_units: int, latency_ms: int, elapsed_ms: int, cited, given) -> int:
    n = conn.execute(
        """INSERT INTO release_runs (mode, stage, ticket_id, actor, correlation_id, decision, reason, source, calls, cost_units,
                                     latency_ms, elapsed_ms, cited, given)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING n""",
        (mode, stage, ticket_id, actor, correlation_id, decision, reason, source, calls, cost_units, latency_ms, elapsed_ms,
         list(cited), list(given))).fetchone()[0]
    conn.commit()
    return n


def recent_runs(conn: psycopg.Connection, limit: int = WINDOW, mode: str | None = None) -> list[dict]:
    """The last `limit` runs, oldest first, optionally only the hidden (shadow) or the shown (served) ones."""
    cur = conn.execute(f"SELECT {', '.join(RUN_FIELDS)} FROM release_runs WHERE %(m)s::text IS NULL OR mode = %(m)s ORDER BY n DESC LIMIT %(l)s",
                       {"m": mode, "l": limit})
    return [dict(zip(RUN_FIELDS, r)) for r in reversed(cur.fetchall())]


def record_gate(conn: psycopg.Connection, fingerprint: str, passed: bool, detail: str) -> None:
    conn.execute("INSERT INTO release_gates (fingerprint, passed, detail) VALUES (%s, %s, %s)", (fingerprint, passed, detail))
    conn.commit()


def latest_gate(conn: psycopg.Connection) -> dict | None:
    row = conn.execute("SELECT n, ts, fingerprint, passed, detail FROM release_gates ORDER BY n DESC LIMIT 1").fetchone()
    return dict(zip(("n", "ts", "fingerprint", "passed", "detail"), row)) if row else None


def gate_ok(conn: psycopg.Connection, fingerprint: str) -> bool:
    """True when the latest gate run passed for exactly this code."""
    g = latest_gate(conn)
    return bool(g and g["passed"] and g["fingerprint"] == fingerprint)


def advance_refusal(current: str, target: str, *, gate_ok: bool, generation_on: bool, cohort: frozenset[str], runs: list[dict],
                    trigger: str | None) -> str | None:
    """None when the stage may change from `current` to `target`, otherwise the sentence that says why not.

    `runs` are the latest runs of the stage being left (hidden runs when leaving shadow, shown runs when leaving the opt-in
    stage). `trigger` is what rules.rollback_reason said about them. Moving back is always allowed.
    """
    if target not in rules.STAGES:
        return f"unknown stage {target!r}. The stages are: {', '.join(rules.STAGES)}"
    here, there = rules.STAGES.index(current), rules.STAGES.index(target)
    if there <= here:
        return None
    if there > here + 1:
        return f"move one stage at a time: {' -> '.join(rules.STAGES)}"
    if not generation_on:
        return "generation is switched off, so there is nothing to release. After the cause is fixed: uv run python -m app.ai switch GENERATION_ENABLED on"
    if not gate_ok:
        return "there is no passing release gate for this code. Run: uv run python -m app.release gate"
    if target in ("opt_in", "general"):
        where = "shadow" if target == "opt_in" else "opt-in"
        if len(runs) < rules.MIN_RUNS:
            return f"the {where} stage needs at least {rules.MIN_RUNS} runs before the next one, there are {len(runs)}"
        if trigger:
            return f"the rollback trigger is tripped by the {where} runs: {trigger}"
    if target == "opt_in" and not cohort:
        return "the opt-in group is empty. Add someone: uv run python -m app.release cohort add <user>"
    return None
