"""Command line for the timed exercise. Run from labs/fde-lab/:  uv run python -m app.exercise <command>

  answer [--old]   print the purchase-order answer of the practice ERP as JSON: version 2 (what it sends now), or version 1 with --old
  report           read both versions with the reader (app/exercise/orders.py) and say whether they give the same expedited orders

No service is started and nothing is written. The answers are built from the seeded data of the practice ERP. Exit 0 done, 1 the two versions disagree, 2 bad arguments.
"""
from __future__ import annotations

import argparse
import json
import sys

from .answer import changed_answer, old_answer
from .orders import expedited_orders, read_orders


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"SKIP exercise: {message}. See: uv run python -m app.exercise --help", file=sys.stderr)
        raise SystemExit(2)


def build_parser() -> Parser:
    p = Parser(prog="python -m app.exercise")
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    sub.add_parser("answer").add_argument("--old", action="store_true")
    sub.add_parser("report")
    return p


def cmd_answer(a) -> int:
    print(json.dumps(old_answer() if a.old else changed_answer(), indent=2))
    return 0


def cmd_report(a) -> int:
    found = {}
    for version, answer in ((1, old_answer()), (2, changed_answer())):
        orders = read_orders(answer)
        found[version] = expedited_orders(orders)
        print(f"version {version} of the answer: {len(orders)} orders read, {len(found[version])} expedited: {' '.join(found[version])}")
    if found[1] != found[2]:
        print(f"FAIL exercise-report: the two versions give different expedited orders ({len(found[1])} and {len(found[2])})")
        return 1
    print(f"PASS exercise-report: both versions give the same {len(found[1])} expedited orders")
    return 0


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    return {"answer": cmd_answer, "report": cmd_report}[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
