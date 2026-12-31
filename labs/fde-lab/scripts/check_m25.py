"""Check the module 25 work.

Usage: uv run python scripts/check_m25.py [core|optional|refusals] [--root DIR]   (default: core)

core      tests       the supplied tests of the interview rules, the clock and the command lines pass
          exercise    the six shipped tests of the timed exercise (app/tests/test_exercise_orders.py) all pass with your reader
          regression  app/tests/test_exercise_mine.py has a test of your own that FAILS by an assertion on the starting reader (not by an error), passes with
                      your reader, and your reader gives the right flag for "Y", "N", true and false
          explain     deliverables/purchasing/test-explanation.md passes `python -m app.interview explain` (5 of 5)
          plan        deliverables/purchasing/plan-30-60-90.md passes `python -m app.interview plan` (5 of 5)
          timer       var/interview-timer.json holds a start and a stop that is not earlier than the start (the time taken is never checked)
optional  roleplay    your interview log and deliverables/purchasing/discovery-readback.md pass `python -m app.interview roleplay` (5 of 5)
          design      deliverables/purchasing/design-review.md passes `python -m app.interview design` (4 of 4)
refusals  (optional) needs your reference files only: a vague explanation, an explanation that blames the quantity, a vague plan, a plan with an owner called
                   "the team", a reader that only reads "Y" and "N", a test that stops with an import error and a test that passes on the starting reader are
                   each refused with the command's own message, and a clock of ten hours is accepted; only a temp folder is written

No service is needed and nothing is started. Your own files are read, never changed. Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m25-...,
FAIL m25-...: ... or SKIP m25-...: ...
--root DIR checks the app in DIR/app (and the files in DIR/deliverables, DIR/var and DIR/packs) instead of this folder.
Two more modes are used by the check itself: `plain FILE` runs the test functions of a file without pytest and prints JSON; `probe` prints what the reader gives
for the four flags; `seed-log` asks the buyer's card five questions in DIR (used by run_check.sh).
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import inspect
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FINAL = {"core": "m25-interview", "optional": "m25-optional", "refusals": "m25-refusals"}
TESTS = ("app/tests/test_interview_timer.py", "app/tests/test_interview_explain.py", "app/tests/test_interview_plan.py", "app/tests/test_interview_roleplay.py",
         "app/tests/test_interview_design.py", "app/tests/test_interview_cli.py")
MINE = "app/tests/test_exercise_mine.py"
SHIPPED = "app/tests/test_exercise_orders.py"
FORMAT = "%Y-%m-%dT%H:%M:%SZ"
QUESTIONS = ("What does a typical day look like?", "Which decision hurts the most?", "How are quantities counted, in cases or pieces?",
             "What is your spending limit?", "What would convince you it works?")
VAGUE_EXPLANATION = {"What failed": "A test failed with a wrong number.", "Why it failed": "There was a bug in the code that reads the answer.",
                     "The fix": "I fixed the bug.", "How I know": "The tests pass now."}
BLAMED_CAUSE = "The quantity of some orders was written as a string and the date of the promise moved, so the reader got the wrong totals in the report."
VAGUE_PLAN = {"Days 1 to 30": ("Learn the product and get to know the team.", "The team"), "Days 31 to 60": ("Start working on a pilot.", "TBD"),
              "Days 61 to 90": ("Hand things over.", "Me")}
BAD_READER = '''"""A reader that only knows version 2 of the answer: "Y" and "N"."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Order:
    po_id: str
    item_id: str
    supplier: str
    status: str
    qty: int
    promised_date: str
    expedited: bool


def read_order(record: dict) -> Order:
    flag = {"Y": True, "N": False}[record["expedited"]]
    return Order(record["po_id"], record["item_id"], record["supplier"], record["status"], int(record["qty"]), record["promised_date"], flag)


def read_orders(answer: dict) -> list[Order]:
    latest = {}
    for record in answer["orders"]:
        order = read_order(record)
        latest[order.po_id] = order
    return list(latest.values())


def expedited_orders(orders) -> list[str]:
    return sorted(o.po_id for o in orders if o.expedited)
'''
IMPORT_ERROR_TEST = "from app.exercise.orders import read_flag_that_does_not_exist\n\n\ndef test_a_no_is_not_expedited():\n    assert read_flag_that_does_not_exist('N') is False\n"
PASSING_TEST = ("from app.exercise.answer import old_answer\nfrom app.exercise.orders import read_order\n\n\n"
                "def test_the_old_answer_reads():\n    assert read_order(old_answer()['orders'][0]).expedited is False\n")


class Cannot(Exception):
    """The check cannot tell (a file it needs is missing): exit 2, never a pass or a fail."""


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m25check-"))
        (self.tmp / "home").mkdir()
        base = {k: os.environ[k] for k in ("PATH", "TERM", "LANG") if k in os.environ}
        self.base = {**base, "HOME": str(self.tmp / "home"), "PYTHONDONTWRITEBYTECODE": "1"}

    def env_for(self, root: Path) -> dict:
        return {**self.base, "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "FDE_LAB_ROOT": str(self.root)}

    def run(self, *args: str, cwd: Path | None = None, root: Path | None = None, timeout: int = 300) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=cwd or self.root, env=self.env_for(root or self.root), capture_output=True, text=True, timeout=timeout)

    def folder(self, name: str) -> Path:
        d = self.tmp / name
        d.mkdir(parents=True)
        return d

    def scratch_root(self, name: str, orders: str | None = None, mine: str | None = None) -> Path:
        """A minimal working folder: the learner's exercise package and tests, optionally with another reader or another test of your own."""
        d = self.folder(name)
        (d / "app" / "tests").mkdir(parents=True)
        shutil.copyfile(self.root / "app" / "__init__.py", d / "app" / "__init__.py")
        shutil.copytree(self.root / "app" / "exercise", d / "app" / "exercise", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(self.root / SHIPPED, d / SHIPPED)
        if (self.root / MINE).is_file():
            shutil.copyfile(self.root / MINE, d / MINE)
        if orders is not None:
            (d / "app" / "exercise" / "orders.py").write_text(orders, encoding="utf-8")
        if mine is not None:
            (d / MINE).write_text(mine, encoding="utf-8")
        return d

    def interview(self, *args: str, cwd: Path) -> subprocess.CompletedProcess:
        return self.run("-m", "app.interview", *args, cwd=cwd)

    def working_folder(self, name: str, **files: str) -> Path:
        """A scratch working folder with files under deliverables/purchasing/ (the app and the pack are the check's own)."""
        d = self.folder(name)
        for fname, text in files.items():
            f = d / "deliverables" / "purchasing" / fname
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        return d


def last(p: subprocess.CompletedProcess) -> str:
    lines = (p.stdout.strip() or p.stderr.strip()).splitlines()
    return lines[-1] if lines else f"exit {p.returncode} with no output"


def not_met(p: subprocess.CompletedProcess) -> list[str]:
    return sorted(re.findall(r"^(\w+)\s+not met", p.stdout, re.M))


def need(e: Env, *names: str) -> None:
    for name in names:
        if not (e.root / name).is_file():
            raise Cannot(f"{name} is not there")


# --- the small plain runner and the probe (run in a subprocess, one folder at a time) -----------------------------

def plain_main(path: str) -> int:
    sys.path.insert(0, os.getcwd())   # the folder being checked comes first: its `app` is the one to import, not the kit's
    results = []
    try:
        spec = importlib.util.spec_from_file_location("m25plain_" + Path(path).stem, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except BaseException as ex:  # noqa: BLE001  (an import error is a result: it is how a test that does not run is told apart from one that fails)
        print(json.dumps([{"name": "<import>", "status": "error", "detail": f"{type(ex).__name__}: {ex}"}]))
        return 0
    for name, fn in inspect.getmembers(mod, inspect.isfunction):
        if not name.startswith("test_") or fn.__module__ != mod.__name__:
            continue
        try:
            if inspect.signature(fn).parameters:
                raise TypeError("this runner calls test functions that take no arguments")
            fn()
            results.append({"name": name, "status": "pass", "detail": ""})
        except AssertionError as ex:
            results.append({"name": name, "status": "fail", "detail": str(ex)[:200]})
        except BaseException as ex:  # noqa: BLE001
            results.append({"name": name, "status": "error", "detail": f"{type(ex).__name__}: {ex}"[:200]})
    print(json.dumps(results))
    return 0


def probe_main() -> int:
    sys.path.insert(0, os.getcwd())
    from app.exercise.answer import changed_answer
    from app.exercise.orders import read_order
    out = []
    for value, _ in json.loads((ROOT / "packs" / "purchasing" / "docs" / "interview.rules.json").read_text(encoding="utf-8"))["exercise"]["probes"]:
        record = dict(changed_answer()["orders"][0])
        record["expedited"] = value
        try:
            out.append({"value": value, "flag": read_order(record).expedited})
        except Exception as ex:  # noqa: BLE001
            out.append({"value": value, "flag": f"{type(ex).__name__}: {ex}"})
    print(json.dumps(out))
    return 0


def seed_log_main(root: str) -> int:
    os.environ["FDE_LAB_ROOT"] = str(Path(root).resolve())
    from fieldkit.cli import main as fde
    for q in QUESTIONS:
        with contextlib.redirect_stdout(io.StringIO()):
            code = fde(["ask", "purchasing", "imran", q])
        if code != 0:
            print(f"SKIP m25-seed-log: fde ask failed for {q!r}")
            return 2
    print(f"asked {len(QUESTIONS)} questions in {root}")
    return 0


def plain(e: Env, root: Path, test: str):
    """Run the test functions of `test` (relative to root) with the app of `root`; the list of results, or the reason it could not be run."""
    p = e.run("-B", str(Path(__file__).resolve()), "plain", str(root / test), cwd=root, root=root)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1]), None
    except (ValueError, IndexError):
        return None, f"the test file could not be run ({last(p)})"


# --- core ---------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=900)
    return None if p.returncode == 0 else f"the tests fail ({last(p)})"


def run_exercise(e: Env, root: Path) -> str | None:
    if not (root / SHIPPED).is_file():
        raise Cannot(f"{SHIPPED} is not there")
    results, why = plain(e, root, SHIPPED)
    if results is None:
        return why
    bad = [r for r in results if r["status"] != "pass"]
    if bad:
        return f"{len(bad)} of {len(results)} shipped tests do not pass with your reader: " + ", ".join(r["name"] for r in bad)
    return None


def part_exercise(e: Env) -> str | None:
    return run_exercise(e, e.root)


def run_regression(e: Env, root: Path) -> str | None:
    mine = root / MINE
    if not mine.is_file():
        return f"{MINE} is not there: write a test of your own first (Part B of the lab)"
    pristine = ROOT.parent / "m25" / "start" / "app" / "exercise" / "orders.py"
    if not pristine.is_file():
        raise Cannot("the starting reader (labs/m25/start/app/exercise/orders.py) is not there to run your test against")
    old = e.scratch_root("regression-old-" + str(len(list(e.tmp.iterdir()))), orders=pristine.read_text(encoding="utf-8"), mine=mine.read_text(encoding="utf-8"))
    results, why = plain(e, old, MINE)
    if results is None:
        return why
    if not results:
        return f"{MINE} has no test_ function"
    errored = [r for r in results if r["status"] == "error"]
    if errored:
        return f"your test stops with an error on the starting reader, not with a failed assertion ({errored[0]['name']}: {errored[0]['detail']}): test through names that already exist"
    if not any(r["status"] == "fail" for r in results):
        return "your test passes on the starting reader, so it does not test the cause: it should fail until the reader is fixed"
    results, why = plain(e, root, MINE)
    if results is None:
        return why
    bad = [r for r in results if r["status"] != "pass"]
    if bad:
        return "your test does not pass with your reader: " + ", ".join(r["name"] for r in bad)
    p = e.run("-B", str(Path(__file__).resolve()), "probe", cwd=root, root=root)
    try:
        got = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return f"the reader could not be probed ({last(p)})"
    want = json.loads((ROOT / "packs" / "purchasing" / "docs" / "interview.rules.json").read_text(encoding="utf-8"))["exercise"]["probes"]
    wrong = [f"{g['value']!r} gives {g['flag']!r}" for g, (_, flag) in zip(got, want) if g["flag"] is not flag]
    if wrong:
        return "the reader gives the wrong flag for " + "; ".join(wrong)
    return None


def part_regression(e: Env) -> str | None:
    return run_regression(e, e.root)


def written(e: Env, command: str, name: str, label: str, count: int) -> str | None:
    if not (e.root / "deliverables" / "purchasing" / name).is_file():
        return f"deliverables/purchasing/{name} is not there (uv run fde doc new {name.removesuffix('.md')} purchasing)"
    p = e.interview(command, cwd=e.root)
    return None if p.returncode == 0 and last(p) == f"PASS {label}: {count} of {count} rules met" else f"it does not pass `python -m app.interview {command}`: {last(p)}"


def part_explain(e: Env) -> str | None:
    return written(e, "explain", "test-explanation.md", "interview-explain", 5)


def part_plan(e: Env) -> str | None:
    return written(e, "plan", "plan-30-60-90.md", "interview-plan", 5)


def part_timer(e: Env) -> str | None:
    f = e.root / "var" / "interview-timer.json"
    if not f.is_file():
        return "no clock record: uv run python -m app.interview timer start, work, then timer stop"
    try:
        record = json.loads(f.read_text(encoding="utf-8"))
        start = datetime.strptime(record["start"], FORMAT)
    except (OSError, ValueError, KeyError, TypeError):
        return "the clock record cannot be read: start again with timer start"
    if "stop" not in record:
        return "the clock was started and never stopped: uv run python -m app.interview timer stop"
    try:
        stop = datetime.strptime(record["stop"], FORMAT)
    except ValueError:
        return "the stop in the clock record is not a time: start again with timer start"
    return "the stop is earlier than the start: start again with timer start" if stop < start else None


CORE = (("tests", part_tests), ("exercise", part_exercise), ("regression", part_regression), ("explain", part_explain), ("plan", part_plan), ("timer", part_timer))


# --- optional -----------------------------------------------------------------------------------------------

def part_roleplay(e: Env) -> str | None:
    if not (e.root / "deliverables" / "purchasing" / "interview-log.md").is_file():
        return 'no interview log: uv run fde ask purchasing imran "Which decision hurts the most?"'
    return written(e, "roleplay", "discovery-readback.md", "interview-roleplay", 5)


def part_design(e: Env) -> str | None:
    return written(e, "design", "design-review.md", "interview-design", 4)


OPTIONAL = (("roleplay", part_roleplay), ("design", part_design))


# --- refusals -----------------------------------------------------------------------------------------------

def with_sections(doc: str, new: dict[str, str]) -> str:
    for heading, body in new.items():
        doc = re.sub(rf"(^## {re.escape(heading)}\n)(.*?)(?=^## |\Z)", lambda m: m.group(1) + body + "\n\n", doc, flags=re.M | re.S)
    return doc.rstrip() + "\n"


def plan_with(doc: str, outcome_owner: dict[str, tuple[str, str]]) -> str:
    for heading, (outcome, owner) in outcome_owner.items():
        doc = re.sub(rf"(^## {re.escape(heading)}\n)(.*?)(?=^## |\Z)", lambda m: m.group(1) + f"Outcome: {outcome}\nOwner: {owner}\n\n", doc, flags=re.M | re.S)
    return doc.rstrip() + "\n"


def part_refusals(e: Env) -> str | None:
    need(e, "deliverables/purchasing/test-explanation.md", "deliverables/purchasing/plan-30-60-90.md", MINE)
    explanation = (e.root / "deliverables/purchasing/test-explanation.md").read_text(encoding="utf-8")
    plan = (e.root / "deliverables/purchasing/plan-30-60-90.md").read_text(encoding="utf-8")

    d = e.working_folder("vague-explanation", **{"test-explanation.md": with_sections(explanation, VAGUE_EXPLANATION)})
    p = e.interview("explain", cwd=d)
    if p.returncode != 1 or last(p) != "FAIL interview-explain: 5 of 5 rules not met":
        return f"a vague explanation should be refused on all five rules: {last(p)}"
    d = e.working_folder("blamed-explanation", **{"test-explanation.md": with_sections(explanation, {"Why it failed": BLAMED_CAUSE})})
    p = e.interview("explain", cwd=d)
    if p.returncode != 1 or not_met(p) != ["cause"]:
        return f"an explanation that blames the quantity should be refused by the cause rule and nothing else: {not_met(p)} {last(p)}"
    d = e.working_folder("vague-plan", **{"plan-30-60-90.md": plan_with(plan, VAGUE_PLAN)})
    p = e.interview("plan", cwd=d)
    if p.returncode != 1 or not_met(p) != ["measurable", "owners"] or last(p) != "FAIL interview-plan: 2 of 5 rules not met":
        return f"a vague plan should be refused by measurable and owners and nothing else: {not_met(p)} {last(p)}"
    d = e.working_folder("team-owner", **{"plan-30-60-90.md": plan_with(plan, {"Days 31 to 60": ("Own one scoped pilot for 10 users, with a written stop condition and a weekly review.", "The team")})})
    p = e.interview("plan", cwd=d)
    if p.returncode != 1 or not_met(p) != ["owners"]:
        return f"an owner called the team should be refused by the owners rule and nothing else: {not_met(p)} {last(p)}"

    d = e.folder("ten-hours")
    (d / "var").mkdir()
    started = (datetime.now(timezone.utc) - timedelta(hours=10)).strftime(FORMAT)
    (d / "var" / "interview-timer.json").write_text(json.dumps({"start": started}), encoding="utf-8")
    p = e.interview("timer", "stop", cwd=d)
    if p.returncode != 0 or "over the practice target" not in p.stdout or not re.search(r"^PASS interview-timer: stopped after 60\d:", p.stdout, re.M):
        return f"a clock of ten hours should be accepted, only shown against the target: {last(p)}"

    if (why := run_exercise(e, e.scratch_root("only-yn", orders=BAD_READER))) is None or "test_the_old_answer_still_reads" not in why:
        return f"a reader that only reads Y and N should fail the test of the old answer: {why}"
    if (why := run_regression(e, e.scratch_root("import-error", mine=IMPORT_ERROR_TEST))) is None or "error on the starting reader" not in why:
        return f"a test that stops with an import error should be refused as an error, not a failed assertion: {why}"
    if (why := run_regression(e, e.scratch_root("passes-at-start", mine=PASSING_TEST))) is None or "passes on the starting reader" not in why:
        return f"a test that passes on the starting reader should be refused: {why}"
    return None


def main(argv: list[str]) -> int:
    if argv[:1] == ["plain"] and len(argv) == 2:
        return plain_main(argv[1])
    if argv[:1] == ["probe"]:
        return probe_main()
    if argv[:1] == ["seed-log"]:
        return seed_log_main(argv[argv.index("--root") + 1] if "--root" in argv else str(ROOT))
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a, _ = ap.parse_known_args(argv)
    except SystemExit:
        print("SKIP m25-interview: usage: check_m25.py [core|optional|refusals] [--root DIR]")
        return 2
    if a.which not in FINAL:
        print("SKIP m25-interview: use core, optional or refusals")
        return 2
    final, root = FINAL[a.which], Path(a.root).resolve()
    if not (root / "app" / "interview").is_dir():
        print(f"SKIP {final}: there is no app/interview in {root}")
        return 2
    e = Env(root)
    failed: list[str] = []
    try:
        parts = {"core": CORE, "optional": OPTIONAL, "refusals": (("refusals", part_refusals),)}[a.which]
        for name, fn in parts:
            try:
                why = fn(e)
            except Cannot as ex:
                print(f"SKIP m25-{name}: {ex}")
                return 2
            if why is None:
                print(f"PASS m25-{name}")
            else:
                print(f"FAIL m25-{name}: {why}")
                failed.append(name)
    finally:
        shutil.rmtree(e.tmp, ignore_errors=True)
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
