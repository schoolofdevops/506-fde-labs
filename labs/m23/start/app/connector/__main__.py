"""Command line for the connector. Run from labs/fde-lab/:  uv run python -m app.connector <command>

  migrate               create the connector's tables in the schema app (safe to repeat)
  sync [--full] [--json]  read the tickets and store them; --full ignores the saved position
  report [--json]       the report of the last run
  quarantine            the records held back by the last run that held any, with the reason
  clear                 empty the connector's tables (the customer's data is not touched)

Exit codes: 0 the run finished and its numbers add up, 1 they do not add up, 2 it could not run
(the ticketing system or the database is not reachable).
"""
from __future__ import annotations

import argparse
import json
import sys

import psycopg

from ..logs import JsonLog
from .filelog import FileLog
from ..observe import tracing
from ..settings import Settings
from . import rules, store
from .source import SourceUnavailable, TicketSource
from .sync import run_sync


def render_report(r: dict) -> str:
    how = "full: every ticket" if r["mode"] == "full" else (f"incremental: since {r['since']}" if r["since"] else "incremental: no saved position, so every ticket")
    reasons = ", ".join(f"{k} {v}" for k, v in r["by_reason"].items()) or "none"
    lines = [
        f"Sync run {r['run_id']} ({how})",
        f"  source_count        {r['source_count']:>4}   records the ticketing system sent",
        f"  synced              {r['synced']:>4}   inserted {r['inserted']}, updated {r['updated']}",
        f"  skipped_duplicate   {r['skipped_duplicate']:>4}   already stored with the same content",
        f"  quarantined         {r['quarantined']:>4}   by reason: {reasons}",
        f"  pages {r['pages']}, retries {r['retries']}, finished_at {r['finished_at']}",
    ]
    if r["schema"]["missing"] or r["schema"]["new"]:
        lines.append(f"  schema change: missing {r['schema']['missing']}, new {r['schema']['new']}")
    lines.append("  numbers add up: " + ("yes" if r["balanced"] else "NO (source_count is not synced + skipped_duplicate + quarantined)"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.connector", description="Ticket connector (synthetic data)")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sync")
    s.add_argument("--full", action="store_true")
    s.add_argument("--json", action="store_true")
    r = sub.add_parser("report")
    r.add_argument("--json", action="store_true")
    for name in ("migrate", "quarantine", "clear"):
        sub.add_parser(name)
    a = p.parse_args(argv)
    cfg = Settings.from_env()
    tracing.configure(cfg.trace_file, "connector")  # module 16: the sync is traced too
    log = FileLog(cfg.log_file, service="connector")
    try:
        conn = store.connect(cfg.db_dsn)
    except psycopg.OperationalError:
        print("SKIP connector: the database is not reachable on 127.0.0.1:5460. Start it with: make db-up", file=sys.stderr)
        return 2
    with conn:
        if a.cmd == "migrate":
            store.migrate(conn)
            print("migrated: " + ", ".join(f"app.{t}" for t in store.TABLES))
            return 0
        if a.cmd == "clear":
            store.clear(conn)
            print("cleared: " + ", ".join(f"app.{t}" for t in store.TABLES))
            return 0
        if a.cmd == "quarantine":
            rows = store.quarantined(conn)
            if not rows:
                print("nothing is in quarantine")
                return 0
            for row in rows:
                print(f"{row['ticket_id'] or '(no id)'}  {row['reason']}  [{row['run_id']}]\n    {rules.WHY[row['reason']]}\n    detail: {row['detail']}")
            return 0
        if a.cmd == "report":
            rep = store.last_report(conn)
            if rep is None:
                print("no run yet: use sync first", file=sys.stderr)
                return 2
            print(json.dumps(rep, indent=2) if a.json else render_report(rep))
            return 0
        try:
            rep = run_sync(TicketSource(cfg, log), conn, log, full=a.full)
        except SourceUnavailable as e:
            conn.rollback()
            print(f"SKIP connector: {e}. Nothing was written.", file=sys.stderr)
            return 2
        print(json.dumps(rep, indent=2) if a.json else render_report(rep))
        return 0 if rep["balanced"] else 1


if __name__ == "__main__":
    sys.exit(main())
