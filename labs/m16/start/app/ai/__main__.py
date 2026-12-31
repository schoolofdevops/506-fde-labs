"""Command line for the model features. Run from labs/fde-lab/:  uv run python -m app.ai <command>

  migrate                      create the table app.settings (safe to repeat) and put both switches back to on
  switches                     print the two switches as the page sees them
  switch <NAME> on|off         turn GENERATION_ENABLED or EXTERNAL_MODEL_CALLS on or off while the app runs
  ask <task> <ticket id>       send one ticket to the model endpoint and print the raw answer, before any check
                               (task is classify_ticket or draft_reply)
  compare <ticket id> [runs]   (optional section) classify one ticket with the recording and with your own model

Exit 0 done, 1 the answer was not usable, 2 cannot tell (database or endpoint not running, no recording, bad arguments).
"""
from __future__ import annotations

import os
import sys

import psycopg

from ..connector import store as ticket_store
from ..evidence import items
from ..settings import Settings
from . import assist, policy, schema, switches
from .adapter import ModelClient, recording_key
from .egress import BLOCKED, Egress

USAGE = "usage: python -m app.ai migrate | switches | switch <NAME> on|off | ask <task> <ticket id> | compare <ticket id> [runs]"


def _payload(conn, task: str, ticket_id: str):
    found = items.gather(conn, ticket_id, "1970-01-01T00:00:00Z")
    if found.ticket is None:
        print(f"SKIP ai: {ticket_id} is not in the synced store. Run: uv run python -m app.connector sync --full", file=sys.stderr)
        return None, None
    in_use = policy.governing(found.items).in_use
    build = assist.classify_payload if task == "classify_ticket" else assist.draft_payload
    return build(found.ticket, in_use), {i["id"] for i in in_use}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] not in ("migrate", "switches", "switch", "ask", "compare"):
        print(USAGE, file=sys.stderr)
        return 2
    cfg = Settings.from_env()
    try:
        conn = ticket_store.connect(cfg.db_dsn)
    except psycopg.OperationalError:
        print("SKIP ai: the database is not reachable on 127.0.0.1:5460. Start it with: make db-up", file=sys.stderr)
        return 2
    with conn:
        if args[0] == "migrate":
            switches.migrate(conn)
            switches.clear(conn)
            print("migrated: app.settings (GENERATION_ENABLED on, EXTERNAL_MODEL_CALLS on)")
            return 0
        if args[0] == "switches":
            now = switches.read(conn, cfg)
            print(f"GENERATION_ENABLED    {'on' if now.generation else 'off'}")
            print(f"EXTERNAL_MODEL_CALLS  {'on' if now.external else 'off'}")
            return 0
        if args[0] == "switch":
            if len(args) != 3 or args[1] not in switches.NAMES or args[2] not in ("on", "off"):
                print(USAGE, file=sys.stderr)
                return 2
            switches.set_row(conn, args[1], args[2], os.environ.get("USER", "unknown"))
            print(f"{args[1]} is now {args[2]} (saved in app.settings; the page reads it on the next request)")
            return 0
        if args[0] == "ask":
            if len(args) != 3 or args[1] not in ("classify_ticket", "draft_reply"):
                print(USAGE, file=sys.stderr)
                return 2
            payload, _ = _payload(conn, args[1], args[2])
            if payload is None:
                return 2
            answer = ModelClient(cfg.model_base_url, cfg.model_api_key, cfg.model_name, cfg.model_timeout, egress=Egress(cfg)).complete(args[1], payload)
            print(f"task {args[1]}, ticket {args[2]}, recording key {recording_key(args[1], payload)[:12]}")
            print(f"source {answer.source}, model {answer.model}, latency_ms {answer.latency_ms}, cost_units {answer.cost_units}")
            if answer.source == "fallback":
                if answer.reason.startswith(BLOCKED):  # module 13: not allowed is not the same as not answering
                    print(f"SKIP ai: {answer.reason}")
                    return 2
                print(f"SKIP ai: {answer.reason}. Is the model endpoint running? Start it with: make m10-mocks")
                return 2
            print(answer.output)
            return 0
        return compare(conn, cfg, args[1:])


def compare(conn, cfg: Settings, args: list[str]) -> int:
    """Classify one ticket with the recording and with the learner's own endpoint, and check each answer the same way."""
    if not args or len(args) > 2 or (len(args) == 2 and not args[1].isdigit()):
        print(USAGE, file=sys.stderr)
        return 2
    runs = int(args[1]) if len(args) == 2 else 3
    base, name = os.environ.get("MODEL_LIVE_BASE_URL"), os.environ.get("MODEL_LIVE_NAME")
    if not base or not name:
        print("SKIP ai: set MODEL_LIVE_BASE_URL and MODEL_LIVE_NAME to your own endpoint and model first (see the lab page)")
        return 2
    payload, known = _payload(conn, "classify_ticket", args[0])
    if payload is None:
        return 2
    clients = [("recording", ModelClient(cfg.model_base_url, cfg.model_api_key, cfg.model_name, cfg.model_timeout, egress=Egress(cfg)), 1),
               ("live", ModelClient(base, os.environ.get("MODEL_LIVE_API_KEY", "none"), name, 120.0, egress=Egress(cfg)), runs)]
    usable = 0
    for label, client, times in clients:
        for n in range(1, times + 1):
            answer = client.complete("classify_ticket", payload)
            if answer.source == "fallback":
                print(f"SKIP ai: the {label} endpoint gave no answer ({answer.reason})")
                return 2
            try:
                c = schema.parse_classification(answer.output, known)
                verdict = f"usable: {c.category}, confidence {c.confidence:.2f}, {c.decision}"
                usable += label == "live"
            except schema.OutputInvalid as e:
                verdict = f"NOT usable: {e}"
            print(f"{answer.source:<9} run {n}  {answer.latency_ms:>6} ms  {answer.cost_units:>5} units  {verdict}")
    print(f"live answers that passed the check: {usable} of {runs}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
