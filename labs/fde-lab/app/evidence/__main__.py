"""Command line for the evidence tables. Run from labs/fde-lab/:  uv run python -m app.evidence <command>

  migrate   create the tables in the schema app and load the synthetic plans and articles (safe to repeat); empties the notes
  reset     empty the notes and the usage events (the plans and articles stay)
"""
from __future__ import annotations

import sys

import psycopg

from ..connector import store as ticket_store
from ..settings import Settings
from . import seed, store


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] not in ("migrate", "reset"):
        print("usage: python -m app.evidence migrate|reset", file=sys.stderr)
        return 2
    try:
        conn = ticket_store.connect(Settings.from_env().db_dsn)
    except psycopg.OperationalError:
        print("SKIP evidence: the database is not reachable on 127.0.0.1:5460. Start it with: make db-up", file=sys.stderr)
        return 2
    with conn:
        if args[0] == "migrate":
            store.migrate(conn)
            store.load_seed(conn)
            store.reset(conn)
            print(f"migrated: app.entitlements ({len(seed.ENTITLEMENTS)} plans), app.documents ({len(seed.DOCUMENTS)} article versions), "
                  f"app.resolutions ({len(seed.RESOLUTIONS)} past resolutions), app.ticket_notes, app.usage_events")
        else:
            store.reset(conn)
            print("emptied: app.ticket_notes, app.usage_events")
    return 0


if __name__ == "__main__":
    sys.exit(main())
