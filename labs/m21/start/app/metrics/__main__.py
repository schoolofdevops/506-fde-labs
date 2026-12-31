"""Command line for adoption and outcome metrics. Run from labs/fde-lab/:  uv run python -m app.metrics <command>

  migrate                          create the table app.practice_cases (empty)
  load [--practice-only]           replay the recorded observation on the real page (as module 18 does, unless it is already loaded)
                                   and load the seeded practice weeks (--practice-only: only the weeks, the page need not run)
  funnel [--json]                  adoption from what the application recorded: shown, eligible, opened, accepted, kept, rejected, completed
  compare [--by all|level|category|category,level] [--json]
                                   eligible cases of the practice weeks, shown the draft against not shown, like with like
  beforeafter [--by all|category] [--json]
                                   every case of the practice weeks, before the pilot against the pilot weeks

Everything here talks to the sandbox only. Exit 0 done, 1 not as required, 2 cannot tell (the page or the database is not running,
nothing loaded yet, bad arguments).
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys

from ..adoption import rules as adoption_rules
from ..adoption import store as adoption_store
from ..adoption.__main__ import cmd_load as observation_load
from ..adoption.__main__ import counts_of, database
from ..observe import report as span_report
from ..observe.__main__ import HOST, PORT, trace_path
from ..release import state as release_state
from ..settings import Settings
from . import report, store

BYS_COMPARE = ("all", "level", "category", "category,level")
BYS_BEFORE = ("all", "category")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"SKIP metrics: {message}. See: uv run python -m app.metrics --help", file=sys.stderr)
        raise SystemExit(2)


def build() -> Parser:
    p = Parser(prog="python -m app.metrics")
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    sub.add_parser("migrate")
    sub.add_parser("load").add_argument("--practice-only", action="store_true")
    sub.add_parser("funnel").add_argument("--json", action="store_true")
    c = sub.add_parser("compare")
    c.add_argument("--by", default="all", choices=BYS_COMPARE)
    c.add_argument("--json", action="store_true")
    b = sub.add_parser("beforeafter")
    b.add_argument("--by", default="all", choices=BYS_BEFORE)
    b.add_argument("--json", action="store_true")
    return p


def cmd_migrate(cfg: Settings) -> int:
    conn = database(cfg)
    if conn is None:
        return 2
    try:
        store.migrate(conn)
        store.clear(conn)
    finally:
        conn.close()
    print("migrated: app.practice_cases (empty)")
    return 0


def cmd_load(a, cfg: Settings) -> int:
    conn = database(cfg)
    if conn is None:
        return 2
    try:
        if not (store.present(conn) and adoption_store.present(conn) and release_state.present(conn)):
            print("SKIP metrics: a table is missing. Run: make m19-migrate", file=sys.stderr)
            return 2
        already = bool(adoption_store.sessions(conn))
    finally:
        conn.close()
    if not already and not a.practice_only:
        held = io.StringIO()
        with contextlib.redirect_stdout(held), contextlib.redirect_stderr(held):
            code = observation_load(cfg)
        if code == 2:
            print(f"SKIP metrics: the page is not running on {HOST}:{PORT}. Start it with: make m19-app", file=sys.stderr)
            return 2
        if code != 0:
            print("FAIL metrics-load: the observation did not load")
            print(held.getvalue().strip())
            return 1
    conn = database(cfg)
    if conn is None:
        return 2
    try:
        found = adoption_store.sessions(conn)
        practice = store.file_rows()
        store.clear(conn)
        store.save(conn, practice)
    finally:
        conn.close()
    analysts = len({s["analyst"] for s in found})
    lines = [["the practice weeks", f"{len(practice)} cases in weeks 1 to {max(r['week'] for r in practice)}", "app.practice_cases (seeded practice data)"]]
    if not a.practice_only:
        lines.insert(0, ["the observation", f"{len(found)} sessions, {analysts} analysts" + (" (it was already loaded)" if already else ", opened on the real page"),
                         "app.session_events, usage events, audit records, release log"])
    print(report.table(["loaded", "what", "from"], lines))
    print("The practice weeks are seeded practice data made for this lab, not Corvane's cases. The observation is recorded, and the page ran for real.")
    return 0


def facts(conn, cfg: Settings) -> dict | None:
    """The counts the funnel needs, from what the application recorded. None when nothing is loaded."""
    if not adoption_store.present(conn):
        print("SKIP metrics: the table app.session_events is missing. Run: make m19-migrate", file=sys.stderr)
        return None
    found = adoption_store.sessions(conn)
    if not found:
        print("SKIP metrics: nothing is loaded yet. Run: uv run python -m app.metrics load", file=sys.stderr)
        return None
    analysts = list(dict.fromkeys(s["analyst"] for s in found))
    usage = counts_of(conn, analysts)
    total = lambda event: sum(n for (_, e), n in usage.items() if e == event)  # noqa: E731
    reads = conn.execute("SELECT count(*) FROM audit_log WHERE action = 'read_ticket' AND actor = ANY(%s) AND correlation_id LIKE 'adopt-%%'", (analysts,)).fetchone()[0]
    served = conn.execute("SELECT count(*), count(*) FILTER (WHERE decision = 'draft'), coalesce(sum(cost_units), 0) FROM release_runs "
                          "WHERE mode = 'served' AND actor = ANY(%s) AND correlation_id LIKE 'adopt-%%'", (analysts,)).fetchone()
    spans = [s for s in span_report.load(trace_path(cfg)) if s["boundary"] == "api" and s["name"] == "assist" and s["correlation_id"].startswith("adopt-")]
    offered = [s for s in found if s["events"] and s["events"][0].get("draft_offered")]
    return {"opened": reads, "sessions": len(found), "served": served[0], "eligible": served[1], "units": int(served[2]),
            "opened_draft": sum(any(e["event"] == "assist_opened" for e in s["events"]) for s in offered),
            "as_is": total("draft_accepted"), "with_edits": total("draft_edited"), "rejected": total("draft_rejected"),
            "kept": sum(adoption_rules.classify(s["events"]) == "used" for s in found),
            "completed": sum(any(e["event"] == "sent" for e in s["events"]) for s in found),
            "no_draft_log": served[0] - served[1], "no_draft_spans": sum(1 for s in spans if s["attrs"].get("fde.ai.decision") != "draft"),
            "no_draft_sessions": len(found) - len(offered)}


def cmd_funnel(a, cfg: Settings) -> int:
    conn = database(cfg)
    if conn is None:
        return 2
    try:
        f = facts(conn, cfg)
    finally:
        conn.close()
    if f is None:
        return 2
    if a.json:
        print(json.dumps(f, sort_keys=True))
        return 0
    print("Adoption, from what the application recorded (the observation: the same tickets worked by each analyst)")
    print(report.render_funnel(f))
    return 0


def practice(cfg: Settings) -> list[dict] | None:
    conn = database(cfg)
    if conn is None:
        return None
    try:
        if not store.present(conn):
            print("SKIP metrics: the table app.practice_cases is missing. Run: make m19-migrate", file=sys.stderr)
            return None
        rows = store.rows(conn)
    finally:
        conn.close()
    if not rows:
        print("SKIP metrics: the practice weeks are not loaded yet. Run: uv run python -m app.metrics load", file=sys.stderr)
        return None
    return rows


def cmd_compare(a, cfg: Settings) -> int:
    rows = practice(cfg)
    if rows is None:
        return 2
    if a.json:
        doc = {"by": a.by, "weeks": report.weeks_text(rows), "groups": report.compare(rows, a.by)}
        if a.by == "all":
            doc["shown"] = report.shown_outcomes(rows)
            doc["level_mix"] = report.level_mix(rows)
        print(json.dumps(doc, sort_keys=True))
        return 0
    print(report.render_compare(rows, a.by))
    return 0


def cmd_beforeafter(a, cfg: Settings) -> int:
    rows = practice(cfg)
    if rows is None:
        return 2
    if a.json:
        print(json.dumps({"by": a.by, "rows": report.before_after(rows, a.by)}, sort_keys=True))
        return 0
    print(report.render_before_after(rows, a.by))
    return 0


def main(argv: list[str] | None = None) -> int:
    a = build().parse_args(argv)
    cfg = Settings.from_env()
    return {"migrate": lambda: cmd_migrate(cfg), "load": lambda: cmd_load(a, cfg), "funnel": lambda: cmd_funnel(a, cfg),
            "compare": lambda: cmd_compare(a, cfg), "beforeafter": lambda: cmd_beforeafter(a, cfg)}[a.command]()


if __name__ == "__main__":
    sys.exit(main())
