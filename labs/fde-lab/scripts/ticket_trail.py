"""Print the event history of a past ticket, from intake to closure. All data is synthetic.

Usage: uv run python scripts/ticket_trail.py TKT-48213      one ticket, step by step
       uv run python scripts/ticket_trail.py --all          a one-line summary of the three tickets
Exit 0 ok, 2 bad arguments or file not found.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("FDE_LAB_ROOT") or Path(__file__).resolve().parent.parent)
FILE = ROOT / "packs" / "support" / "fixtures" / "last-three-tickets.json"


def totals(ticket: dict) -> dict:
    t = {"wait": 0, "lookup": 0, "reply": 0, "reopens": 0}
    for e in ticket["events"]:
        if e["kind"] in t:
            t[e["kind"]] += e["minutes"]
        if e["kind"] == "reopen":
            t["reopens"] += 1
            t["wait"] += e["minutes"]
    return t


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: ticket_trail.py TKT-NNNNN | --all")
        return 2
    if not FILE.is_file():
        print(f"SKIP ticket-trail: {FILE.name} not found")
        return 2
    tickets = json.loads(FILE.read_text(encoding="utf-8"))["tickets"]
    if argv[0] == "--all":
        print(f"{'ticket':<10} {'waiting':>8} {'copying':>8} {'writing':>8} {'reopened':>9}   (minutes)")
        for t in tickets:
            x = totals(t)
            print(f"{t['id']:<10} {x['wait']:>8} {x['lookup']:>8} {x['reply']:>8} {x['reopens']:>9}")
        return 0
    found = [t for t in tickets if t["id"] == argv[0]]
    if not found:
        print(f"unknown ticket {argv[0]!r}; known: {', '.join(t['id'] for t in tickets)}")
        return 2
    t = found[0]
    print(f"{t['id']}  {t['subject']}  ({t['customer']}, synthetic)")
    for e in t["events"]:
        print(f"  {e['ts'][:16].replace('T', ' ')}  {e['kind']:<7} {e['system']:<12} {e['minutes']:>4} min  {e['action']}")
    x = totals(t)
    print(f"waiting {x['wait']} min, copying evidence {x['lookup']} min, writing the reply {x['reply']} min")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
