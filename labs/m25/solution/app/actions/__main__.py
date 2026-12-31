"""Command line for the tools and the note action. Run from labs/fde-lab/:  uv run python -m app.actions <command>

  migrate                    create this module's tables (safe to repeat), empty them, and put back the one stale approval
  compare <ticket id>        run the fixed workflow and the model-chosen lookups for one ticket, side by side
                             (--json prints the same as one JSON object)
  notes <ticket id>          the notes the ticketing sandbox holds for one ticket
  approvals [ticket id]      the approvals, with their status as of now
  audit [ticket id]          the audit records, oldest first

Exit 0 done, 1 the model's path took evidence that does not belong to the ticket, 2 cannot tell
(database, sandbox or model endpoint not running, unknown ticket, bad arguments).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import psycopg

from ..ai.adapter import ModelClient
from ..ai.egress import BLOCKED, Egress
from ..authz import gate, rules
from ..connector.source import SourceUnavailable
from ..errors import AppError
from ..evidence import store
from ..settings import Settings
from . import approvals, lookup, service

USAGE = "usage: python -m app.actions migrate | compare <ticket id> [--json] | notes <ticket id> | approvals [ticket id] | audit [ticket id]"
SCHEMA_FILE = Path(__file__).with_name("schema.sql")
FETCHED = "1970-01-01T00:00:00Z"  # the comparison does not show fetch times


def migrate(conn) -> None:
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.execute("TRUNCATE approvals, note_actions, audit_log RESTART IDENTITY")
    approvals.seed_stale(conn)
    conn.commit()


def _name(item: dict) -> str:
    version = f" v{item['version']}" if item["version"] else ""
    extra = f", {item['authority']}" if item["authority"] else ""
    return f"{item['id']} ({item['ref']}{version}{extra})"


def _print_path(title: str, path: lookup.Path) -> None:
    plural = lambda n, word: f"{n} {word}" + ("" if n == 1 else "s")  # noqa: E731
    print(f"{title:<15} {plural(path.lookups, 'lookup')}, {plural(len(path.calls), 'model call')}, {path.cost_units} cost units ({path.ended})")
    for n, step in enumerate(path.steps, 1):
        asked = step.arguments.get("ticket_id", json.dumps(step.arguments)) if isinstance(step.arguments, dict) else str(step.arguments)
        outcome = f"REFUSED: {step.refused}" if step.refused else (", ".join(step.found) or "nothing found")
        print(f"  {n}. {step.tool:<22} {asked:<10} {outcome}")


def compare(s: service.Session, ticket_id: str, as_json: bool) -> int:
    ticket = store.ticket(s.conn, ticket_id)
    if ticket is None:
        print(f"SKIP actions: {ticket_id} is not in the synced store. Run: uv run python -m app.connector sync --full", file=sys.stderr)
        return 2
    gate.authorize(s.conn, s.actor, "compare", ticket_id, ticket["customer_id"], s.correlation_id)  # module 14
    audiences = rules.audiences(s.actor)
    cfg = s.cfg
    model = ModelClient(cfg.model_base_url, cfg.model_api_key, cfg.model_name, cfg.model_timeout, s.log, egress=Egress(cfg))
    fixed = lookup.fixed(s.conn, ticket, FETCHED, audiences)
    chosen = lookup.chosen(s.conn, ticket, model, FETCHED, s.correlation_id, audiences)
    blocked = bool(chosen.calls) and chosen.calls[0].source == "fallback" and chosen.calls[0].reason.startswith(BLOCKED)
    if chosen.calls and chosen.calls[0].source == "fallback" and not blocked:
        print(f"SKIP actions: {chosen.ended}. Is the model endpoint running? Start it with: make m13-mocks", file=sys.stderr)
        return 2
    if blocked:  # module 13: the model was not asked, on purpose. The fixed workflow stands on its own.
        reason = chosen.calls[0].reason
        if as_json:
            print(json.dumps({"ticket_id": ticket_id, "fixed": {"lookups": fixed.lookups, "model_calls": 0, "cost_units": 0}, "chosen": None, "blocked": reason}))
        else:
            print(f"{ticket_id} ({ticket['category']}, customer {ticket['customer_id']}): {ticket['subject']}")
            _print_path("fixed workflow", fixed)
            print(f"model chooses   not asked: {reason}")
        return 0
    missed, foreign = lookup.missed(fixed, chosen), lookup.foreign(fixed, chosen)
    if as_json:
        side = lambda p: {"lookups": p.lookups, "model_calls": len(p.calls), "cost_units": p.cost_units, "ended": p.ended,  # noqa: E731
                          "steps": [{"tool": x.tool, "arguments": x.arguments, "found": x.found, "refused": x.refused} for x in p.steps]}
        print(json.dumps({"ticket_id": ticket_id, "fixed": side(fixed), "chosen": side(chosen),
                          "missed": [_name(i) for i in missed], "foreign": [_name(i) for i in foreign]}))
    else:
        print(f"{ticket_id} ({ticket['category']}, customer {ticket['customer_id']}): {ticket['subject']}")
        _print_path("fixed workflow", fixed)
        _print_path("model chooses", chosen)
        if chosen.refused:
            print("The request was refused before anything was looked up. This ticket goes through the fixed workflow.")
        else:
            print("missed by the model's path: " + (", ".join(_name(i) for i in missed) or "nothing"))
        if foreign:
            print("NOT ABOUT THIS TICKET: " + ", ".join(_name(i) for i in foreign))
    return 1 if foreign else 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    if not args or args[0] not in ("migrate", "compare", "notes", "approvals", "audit") or len(args) > 2 \
            or (args[0] in ("compare", "notes") and len(args) != 2) or (args[0] == "migrate" and len(args) != 1):
        print(USAGE, file=sys.stderr)
        return 2
    target = args[1] if len(args) == 2 else None
    try:
        with service.session() as s:
            if args[0] == "migrate":
                migrate(s.conn)
                print("migrated: app.approvals (1 stale approval, apr-1), app.note_actions, app.audit_log")
                return 0
            if args[0] == "compare":
                return compare(s, target, as_json)
            if args[0] == "notes":
                found = s.sandbox_notes(target)
                for n in found:
                    print(f"{n['id']}  {n['created_at']}  by {n['author']:<8} key {n['external_ref']}  {n['body']}")
                print(f"{len(found)} notes on {target} in the ticketing sandbox")
                return 0
            if args[0] == "approvals":
                for a in s.approvals(target):
                    print(f"{a['approval_id']:<7} {a['status']:<9} {a['action']} on {a['ticket_id']} for {a['actor']}, "
                          f"approved by {a['approved_by'] or '-'}, expires {a['expires_at']}")
                return 0
            for r in s.audit(target):
                print(f"{r['audit_id']:<7} {r['ts']}  {r['actor']:<7} {r['action']:<17} {r['target']:<10} {r['decision']:<9} "
                      f"{r['reason'] or '-':<21} {r['approval_id'] or '-':<6} {r['correlation_id']}")
            return 0
    except AppError as e:  # module 14: a refusal is an answer, not a crash
        print(f"DENIED actions: {e.code}: {e.message}", file=sys.stderr)
        return 1
    except psycopg.OperationalError:
        print("SKIP actions: the database is not reachable on 127.0.0.1:5460. Start it with: make db-up", file=sys.stderr)
        return 2
    except psycopg.errors.UndefinedTable:
        print("SKIP actions: this module's tables are missing. Run: make m11-migrate", file=sys.stderr)
        return 2
    except SourceUnavailable as e:
        print(f"SKIP actions: {e}. Is the ticketing sandbox running? Start it with: make m11-mocks", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
