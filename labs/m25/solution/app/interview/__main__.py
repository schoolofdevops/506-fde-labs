"""Command line for the interview practice. Run from labs/fde-lab/:  uv run python -m app.interview <command>

  timer start|stop|show   the clock of the timed exercise (your own start and stop; the time is shown, never judged)
  explain                 your explanation of the failing test (deliverables/purchasing/test-explanation.md): five rules
  plan                    your 30/60/90-day plan (deliverables/purchasing/plan-30-60-90.md): five rules
  roleplay [start]        (optional) the discovery role-play: your questions in the interview log and your readback
  design                  (optional) your answers to the system design review (deliverables/purchasing/design-review.md)

Nothing here starts a service, reaches the network or changes a file of yours, except the clock record in var/ and the role-play marker. It cannot see
whether an assistant helped you: the explanation is yours to write alone. Exit 0 done, 1 not as required, 2 cannot tell (a file is missing, bad arguments).
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from ..metrics.report import table
from . import design, explain, plan, roleplay, timer
from .text import Result, load

DELIVERABLES = Path("deliverables") / "purchasing"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"SKIP interview: {message}. See: uv run python -m app.interview --help", file=sys.stderr)
        raise SystemExit(2)


def build_parser() -> Parser:
    p = Parser(prog="python -m app.interview")
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    t = sub.add_parser("timer")
    t.add_argument("action", choices=["start", "stop", "show"])
    for name in ("explain", "plan", "design"):
        sub.add_parser(name)
    r = sub.add_parser("roleplay")
    r.add_argument("action", nargs="?", choices=["start"])
    return p


def skip(label: str, message: str) -> int:
    print(f"SKIP {label}: {message}", file=sys.stderr)
    return 2


def report(label: str, results: list[Result]) -> int:
    print(table(["rule", "result", "why"], [[r.id, "ok" if r.ok else "not met", r.why] for r in results]))
    failed = [r for r in results if not r.ok]
    if failed:
        print(f"FAIL {label}: {len(failed)} of {len(results)} rules not met")
        return 1
    print(f"PASS {label}: {len(results)} of {len(results)} rules met")
    return 0


def read(name: str, kind: str, label: str):
    f = DELIVERABLES / name
    if not f.is_file():
        return None, skip(label, f"{f.as_posix()} is not there. Create it: uv run fde doc new {kind} purchasing")
    return f.read_text(encoding="utf-8"), 0


# --- the clock -------------------------------------------------------------------------------------------

def cmd_timer(a) -> int:
    label = "interview-timer"
    cfg = load()["timer"]
    try:
        if a.action == "start":
            record = timer.start(timer.PATH)
            print(f"Clock started at {record['start']} (UTC). Work on your own from here: the exercise is how you find out whether you can.")
            print("Stop the clock when the tests pass: uv run python -m app.interview timer stop")
            print(f"PASS {label}: started")
            return 0
        record = timer.read(timer.PATH)
        if a.action == "show":
            if not record:
                return skip(label, "no clock record yet. Start it: uv run python -m app.interview timer start")
            seconds = timer.elapsed(record)
            if seconds is None:
                print(f"Clock started at {record.get('start')}, not stopped yet.")
            else:
                print(f"Started {record['start']}, stopped {record['stop']}. Elapsed {timer.clock(seconds)}, {timer.verdict(seconds, cfg['target_minutes'])}")
            return 0
        already = bool(record and "stop" in record)
        record = timer.stop(timer.PATH)
    except timer.TimerError as e:
        return skip(label, str(e))
    seconds = timer.elapsed(record)
    if seconds is None:
        return skip(label, "the clock record has no readable start or stop. Start again: uv run python -m app.interview timer start")
    print(("The clock was already stopped; the first stop is kept. " if already else "Clock stopped. ") + f"Elapsed {timer.clock(seconds)}, {timer.verdict(seconds, cfg['target_minutes'])}")
    print(f"PASS {label}: stopped after {timer.clock(seconds)}")
    return 0


# --- the written pieces ------------------------------------------------------------------------------------

def cmd_explain(a) -> int:
    doc, code = read("test-explanation.md", "test-explanation", "interview-explain")
    if doc is None:
        return code
    got, expected = explain.real_numbers()
    return report("interview-explain", explain.check(doc, got, expected, load()["explain"]))


def cmd_plan(a) -> int:
    doc, code = read("plan-30-60-90.md", "plan-30-60-90", "interview-plan")
    if doc is None:
        return code
    return report("interview-plan", plan.check(doc, load()["plan"]))


def cmd_design(a) -> int:
    doc, code = read("design-review.md", "design-review", "interview-design")
    if doc is None:
        return code
    return report("interview-design", design.check(doc, Path("."), load()["design"]))


def cmd_roleplay(a) -> int:
    label = "interview-roleplay"
    log = DELIVERABLES / "interview-log.md"
    if a.action == "start":
        count = len(roleplay.entries(log.read_text(encoding="utf-8"))) if log.is_file() else 0
        roleplay.mark(roleplay.MARKER, count)
        print(f"Role-play started: {count} earlier questions are not counted. You play the engineer, the card plays the buyer. Give yourself ten minutes.")
        print('Ask one thing at a time: uv run fde ask purchasing imran "..."   then write the readback: uv run fde doc new discovery-readback purchasing')
        print(f"PASS {label}: started")
        return 0
    if not log.is_file():
        return skip(label, 'interview-log.md is not there: ask the buyer first: uv run fde ask purchasing imran "Which decision hurts the most?"')
    mine = roleplay.since(roleplay.MARKER, roleplay.entries(log.read_text(encoding="utf-8")))
    readback_file = DELIVERABLES / "discovery-readback.md"
    if readback_file.is_file():
        readback = readback_file.read_text(encoding="utf-8")
    else:
        readback = ""
        print("discovery-readback.md is not there yet (uv run fde doc new discovery-readback purchasing); the rules about it cannot be met")
    return report(label, roleplay.check(mine, readback, load()["roleplay"]))


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    return {"timer": cmd_timer, "explain": cmd_explain, "plan": cmd_plan, "design": cmd_design, "roleplay": cmd_roleplay}[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
