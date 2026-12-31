"""Command line for reusing the connector. Run from labs/fde-lab/:  uv run python -m app.reuse <command>

  init                 write deliverables/support/profiles/corvane.toml (read out of the connector) and carrier.toml (a starter to fill in)
  profile NAME         print the settings of one profile and say which are blank or wrong
  run NAME             read the source of that profile with the shared reader and print the counts
  inventory            what is shared code, what is profile, and what could not be generalised, and why
  evidence             how often each friction occurred, counted from what the application recorded
  checkpoint           the three pieces of the checkpoint (executive review, technical handover, product memo): present or missing

Everything here talks to the sandbox only. Exit 0 done, 1 not as required, 2 cannot tell (a file is missing, a service is not running,
bad arguments).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import httpx

from ..connector.source import SourceUnavailable
from ..metrics.report import table
from ..settings import ENV_FILE, Settings, read_env_file
from . import evidence, inventory, profile, reader

BASE = Path("deliverables") / "support"
TEMPLATE = Path(__file__).with_name("carrier.template.toml")
PIECES = (("the executive review (the recommendation)", "module 20", "recommendation"),
          ("the technical handover (the runbook)", "module 21", "runbook"),
          ("the short product memo", "module 22", "product-proposal"))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"SKIP reuse: {message}. See: uv run python -m app.reuse --help", file=sys.stderr)
        raise SystemExit(2)


def build() -> Parser:
    p = Parser(prog="python -m app.reuse")
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    sub.add_parser("init")
    sub.add_parser("profile").add_argument("name")
    sub.add_parser("run").add_argument("name")
    sub.add_parser("inventory")
    sub.add_parser("evidence")
    sub.add_parser("checkpoint")
    return p


def path_of(name: str) -> Path:
    return profile.PROFILE_DIR / f"{name}.toml"


def cmd_init(a) -> int:
    profile.PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        corvane = profile.render(profile.from_code(), "The profile of the first source: Corvane's ticketing system. Read out of the connector, not typed.")
    except profile.ProfileError as e:
        print(f"SKIP reuse: {e}", file=sys.stderr)
        return 2
    for name, text, what in (("corvane", corvane, f"{len(profile.NAMES)} settings, read from the carried connector"),
                             ("carrier", TEMPLATE.read_text(encoding="utf-8"), "16 blank settings to fill in")):
        f = path_of(name)
        if f.exists():
            print(f"kept {f.as_posix()} (it already exists)")
        else:
            f.write_text(text, encoding="utf-8")
            print(f"created {f.as_posix()} ({what})")
    return 0


def cmd_profile(a) -> int:
    f = path_of(a.name)
    try:
        d = profile.read_dict(f)
    except profile.ProfileError as e:
        print(f"SKIP reuse: {e}", file=sys.stderr)
        return 2
    print(table(["setting", "value", "check"], [[s, v if len(v) <= 40 else v[:37] + "...", c] for s, v, c in profile.rows(d)]))
    found = profile.problems(d)
    if found:
        print(f"FAIL reuse-profile: {a.name} has {profile.summary(d)}")
        return 1
    print(f"PASS reuse-profile: {a.name}: {len(profile.NAMES)} settings, all filled in and consistent")
    return 0


def finished(name: str):
    """The profile if its file is there and complete, else None after saying what to do."""
    f = path_of(name)
    try:
        d = profile.read_dict(f)
    except profile.ProfileError as e:
        print(f"SKIP reuse: {e}", file=sys.stderr)
        return None
    if profile.problems(d):
        print(f"SKIP reuse: the profile {name} has {profile.summary(d)}. Fix it: uv run python -m app.reuse profile {name}", file=sys.stderr)
        return None
    try:
        return profile.from_dict(d, name)
    except profile.ProfileError as e:
        print(f"SKIP reuse: {f.as_posix()}: {e}", file=sys.stderr)
        return None


def cmd_run(a) -> int:
    p = finished(a.name)
    if p is None:
        return 2
    values = {**read_env_file(ENV_FILE), **os.environ}
    base_url = values.get(p.base_url_env) or p.base_url_default
    token = values.get(p.token_env, "") if p.token_env else ""
    try:
        r = reader.run(p, base_url, token, log_path=Path("var") / "reuse.log")
    except (SourceUnavailable, httpx.HTTPError) as e:
        print(f"SKIP reuse: {a.name} could not be read from {base_url} ({e}). Start the services: make m22-mocks", file=sys.stderr)
        return 2
    reasons = ", ".join(f"{k} {v}" for k, v in r.by_reason.items()) or "none"
    print(f"Read {a.name} with deliverables/support/profiles/{a.name}.toml (the same reader and the same retry code for every source)")
    print(f"  source_count   {r.source_count:>5}   records the source sent")
    print(f"  mapped         {len(r.mapped):>5}   as the canonical record: id, title, status, kind, account, created_at, modified_at")
    print(f"  repeats        {r.repeats:>5}   same id, same time, same content: counted once")
    print(f"  held           {len(r.held):>5}   by reason: {reasons}")
    print(f"  pages {r.pages}, retries {r.retries}")
    if r.mapped:
        m = r.mapped[0]
        print(f"  first record   {m['id']}  {m['status']}  modified {m['modified_at']}")
    print(f"  numbers add up: {'yes' if r.balanced else 'NO'}")
    return 0 if r.balanced else 1


def cmd_inventory(a) -> int:
    first, second = finished("corvane"), finished("carrier")
    if first is None or second is None:
        return 2
    print(inventory.render(first, second), end="")
    return 0


def cmd_evidence(a) -> int:
    from ..adoption.__main__ import database
    conn = database(Settings.from_env())
    if conn is None:
        return 2
    try:
        found = evidence.collect(conn)
    finally:
        conn.close()
    if found is None:
        print("SKIP reuse: nothing is loaded yet. Run: uv run python -m app.metrics load", file=sys.stderr)
        return 2
    differ = None
    try:
        pair = [profile.load(path_of(n)) for n in ("corvane", "carrier")]
        if not any(profile.problems(profile.read_dict(path_of(n))) for n in ("corvane", "carrier")):
            differ = (inventory.differing(*pair), len(profile.NAMES))
    except profile.ProfileError:
        pass
    print(evidence.render(found, differ), end="")
    return 0


def cmd_checkpoint(a) -> int:
    from fieldkit import docs
    rows, memo_ok = [], False
    for label, module, kind in PIECES:
        f = BASE / f"{kind}.md"
        if not f.is_file():
            rows.append([label, module, f.name, "missing", "not written: not made up here"])
            continue
        res = docs.check_text(docs.load_spec("support", kind), f.read_text(encoding="utf-8"))
        rows.append([label, module, f.name, "present", "passes its check" if res.ok else "does not pass: " + "; ".join(res.problems)])
        memo_ok = res.ok if kind == "product-proposal" else memo_ok
    print(table(["piece", "module", "file", "status", "note"], rows))
    others = sum(r[3] == "missing" for r in rows[:2])
    if not memo_ok:
        print("FAIL reuse-checkpoint: the product memo is missing or does not pass its check")
        return 1
    print(f"PASS reuse-checkpoint: the product memo is present and passes its check; {others} other piece{'' if others == 1 else 's'} listed as missing")
    return 0


def main(argv: list[str] | None = None) -> int:
    a = build().parse_args(argv)
    return {"init": cmd_init, "profile": cmd_profile, "run": cmd_run, "inventory": cmd_inventory, "evidence": cmd_evidence,
            "checkpoint": cmd_checkpoint}[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
