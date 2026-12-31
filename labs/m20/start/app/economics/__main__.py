"""Command line for the business case. Run from labs/fde-lab/:  uv run python -m app.economics <command>

  init [--force]          write deliverables/support/assumptions.toml from the course's synthetic worked exercise (it never replaces your file unless --force)
  cost [--file F] [--json]
                          read the assumptions file and print the assumptions, the recorded and practice figures beside them, one month at a low,
                          expected and high value, the break-even and the recommendation the numbers support

Nothing here writes to the database. Exit 0 done, 2 cannot tell (no assumptions file, a file that cannot be read, bad arguments).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..settings import Settings
from . import measured, model, store

DEFAULT_FILE = Path(__file__).with_name("assumptions.default.toml")
WORK_FILE = Path("deliverables") / "support" / "assumptions.toml"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"SKIP economics: {message}. See: uv run python -m app.economics --help", file=sys.stderr)
        raise SystemExit(2)


def build() -> Parser:
    p = Parser(prog="python -m app.economics")
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    sub.add_parser("init").add_argument("--force", action="store_true")
    c = sub.add_parser("cost")
    c.add_argument("--file", default=str(WORK_FILE))
    c.add_argument("--json", action="store_true")
    return p


def cmd_init(a) -> int:
    if WORK_FILE.exists() and not a.force:
        print(f"{WORK_FILE.as_posix()} already exists, so it was not changed. Open it in your editor (--force starts it again from the course's figures).")
        return 0
    WORK_FILE.parent.mkdir(parents=True, exist_ok=True)
    WORK_FILE.write_text(DEFAULT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"created {WORK_FILE.as_posix()}")
    return 0


def cmd_cost(a, cfg: Settings) -> int:
    path = Path(a.file)
    if not path.is_file():
        print(f"SKIP economics: {path.as_posix()} is not there. Create it with: uv run python -m app.economics init", file=sys.stderr)
        return 2
    try:
        parsed = model.parse(path.read_text(encoding="utf-8"))
    except model.AssumptionError as e:
        print(f"SKIP economics: {path.as_posix()}: {e}", file=sys.stderr)
        return 2
    results, be, rec = model.evaluate(parsed)
    found = store.recorded(cfg)
    if a.json:
        print(json.dumps(model.as_json(path.as_posix(), parsed, results, be, rec, found), sort_keys=True))
        return 0
    print(model.render(path.as_posix(), parsed, results, be, rec, measured.render_recorded(found, parsed["expected"]["cost_per_attempt"])))
    return 0


def main(argv: list[str] | None = None) -> int:
    a = build().parse_args(argv)
    if a.command == "init":
        return cmd_init(a)
    return cmd_cost(a, Settings.from_env())


if __name__ == "__main__":
    sys.exit(main())
