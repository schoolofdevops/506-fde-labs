"""Command line for the handover. Run from labs/fde-lab/:  uv run python -m app.handover <command>

  init                         write deliverables/support/ownership.toml from the course's starting rows (it never replaces your file)
  drill [--as USER]            the reverse demo: USER (kenji, the administrator, by default) runs every step of deliverables/support/runbook.md
                               as written and the command prints each step's result; --as dmitri plays the vendor's engineer
  owners [--file F]            print who owns each alert, switch and recurring job, and say what is wrong with the table
  pack                         build the handover pack: the index of what exists and what is missing, and a copy of what exists
  revoke USER --reason TEXT [--by U]   take USER's access away (the page refuses USER from the next request); default --by kenji
  restore USER [--by U]        give it back

Exit 0 done, 1 not as required, 2 cannot tell (a file is missing, the page or the database is not running, bad arguments).
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import psycopg

from ..connector import store as ticket_store
from ..settings import Settings
from . import access, drill, ownership, pack

BASE = Path("deliverables") / "support"
OWNERS_FILE = BASE / "ownership.toml"
DEFAULT_OWNERS = Path(__file__).with_name("ownership.default.toml")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"SKIP handover: {message}. See: uv run python -m app.handover --help", file=sys.stderr)
        raise SystemExit(2)


def build() -> Parser:
    p = Parser(prog="python -m app.handover")
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    sub.add_parser("init")
    d = sub.add_parser("drill")
    d.add_argument("--as", dest="user", default="kenji")
    o = sub.add_parser("owners")
    o.add_argument("--file", default=str(OWNERS_FILE))
    sub.add_parser("pack")
    r = sub.add_parser("revoke")
    r.add_argument("user")
    r.add_argument("--reason", required=True)
    r.add_argument("--by", default="kenji")
    s = sub.add_parser("restore")
    s.add_argument("user")
    s.add_argument("--by", default="kenji")
    return p


def cmd_init() -> int:
    if OWNERS_FILE.exists():
        print(f"{OWNERS_FILE.as_posix()} already exists, so it was not changed. Open it in your editor.")
        return 0
    OWNERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    OWNERS_FILE.write_text(DEFAULT_OWNERS.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"created {OWNERS_FILE.as_posix()}")
    return 0


def cmd_owners(a) -> int:
    path = Path(a.file)
    if not path.is_file():
        print(f"SKIP handover: {path.as_posix()} is not there. Create it with: uv run python -m app.handover init", file=sys.stderr)
        return 2
    try:
        rows = ownership.parse(path.read_text(encoding="utf-8"))
    except ValueError as e:
        print(f"SKIP handover: {e}", file=sys.stderr)
        return 2
    print(f"Who owns what at Corvane ({path.as_posix()})")
    print()
    print(ownership.render(rows))
    print()
    found = ownership.problems(rows)
    for line in found:
        print(f"problem: {line}")
    if found:
        print(f"FAIL handover-owners: {drill.plural(len(found), 'problem')}")
        return 1
    print(f"PASS handover-owners: {len(rows)} things, each with a Corvane owner and a Corvane backup")
    return 0


def check_doc(kind: str, text: str) -> list[str]:
    from fieldkit import docs   # the kit's checker: the same one `uv run fde doc check` runs
    return [] if docs.check_text(docs.load_spec("support", kind), text).ok else ["does not pass"]


def cmd_pack() -> int:
    root = Path(".")
    rows = pack.build(root, check_doc)
    print("Handover pack: what Corvane is given")
    print()
    print(pack.table(rows))
    print()
    target = root / pack.PACK_DIR
    target.mkdir(parents=True, exist_ok=True)
    (target / "index.md").write_text(pack.index_markdown(rows), encoding="utf-8")
    copied = 0
    for r in rows:
        src = root / BASE / r["file"]
        if r["ok"] and src.is_file():
            shutil.copy2(src, target / r["file"])
            copied += 1
    ok, text = pack.verdict(rows)
    print(f"index and {copied} {'copy' if copied == 1 else 'copies'} written to {pack.PACK_DIR.as_posix()}/")
    print(f"{'PASS' if ok else 'FAIL'} handover-pack: {text}")
    return 0 if ok else 1


def cmd_access(a, revoke: bool) -> int:
    from ..identity import PRINCIPALS
    from ..observe import tracing
    from ..observe.__main__ import DEV_TICKETS, HOST, PORT, trace_path, visit
    if a.user not in PRINCIPALS:
        print(f"FAIL handover: {a.user} is not a known user")
        return 1
    cfg = Settings.from_env()
    try:
        conn = ticket_store.connect(cfg.db_dsn)
    except psycopg.OperationalError:
        print("SKIP handover: the database is not reachable on 127.0.0.1:5460. Start it with: make db-up", file=sys.stderr)
        return 2
    tracing.configure(trace_path(cfg), "browser")
    path = f"/tickets/{DEV_TICKETS[0]}"
    try:
        with conn:
            if revoke:
                before, _, _ = visit(a.user, "GET", path, "handover-before")
                access.revoke(conn, a.user, a.by, a.reason)
                print(f"revoked: {a.user} (by {a.by}; reason: {a.reason})")
            else:
                before = 0
                had = access.restore(conn, a.user, a.by)
                print(f"restored: {a.user} (by {a.by})" if had else f"{a.user} was not revoked: nothing changed")
    except access.Refused as e:
        print(f"FAIL handover: {e}")
        return 1
    except psycopg.errors.UndefinedTable:
        print("SKIP handover: the revocation list is missing. Run: make m21-migrate", file=sys.stderr)
        return 2
    after, _, _ = visit(a.user, "GET", path, "handover-after")
    if after == 0:
        print(f"SKIP handover: the page is not running on {HOST}:{PORT}, so the effect was not checked. Start it with: make m21-app", file=sys.stderr)
        return 2
    if revoke:
        print(f"{a.user} opening {DEV_TICKETS[0]}: {before} before, {after} now")
        if after != 403:
            print(f"FAIL handover: the page still answers {a.user} with {after}")
            return 1
    else:
        print(f"{a.user} opening {DEV_TICKETS[0]}: {after} now")
    return 0


def main(argv: list[str] | None = None) -> int:
    a = build().parse_args(argv)
    if a.command == "init":
        return cmd_init()
    if a.command == "drill":
        return drill.run(a.user)
    if a.command == "owners":
        return cmd_owners(a)
    if a.command == "pack":
        return cmd_pack()
    return cmd_access(a, a.command == "revoke")


if __name__ == "__main__":
    sys.exit(main())
