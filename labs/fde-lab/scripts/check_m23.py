"""Check the module 23 work.

Usage: uv run python scripts/check_m23.py [core|optional|refusals] [--root DIR]   (default: core)

core      tests      the pure tests of the module pass (acceptance rules, plan rules, measures, self-assessment)
          erp        the practice ERP answers with the counts of its seed, refuses a purchase with 405 and a request with no token with 401
          interview  a scripted interview in a scratch lab root: a vague question reveals nothing, three specific ones reveal exactly decision, units, budget
          profile    deliverables/purchasing/profiles/erp.toml prints a table and passes; the starter fails with exactly 16 blank settings
          contract   the six contract tests of module 22 pass for the third source
          run        the ERP is read with the shared reader: the counts equal an independent count of the seed, the numbers add up; `limits` names
                     the four fields that do not reach the canonical record
          baseline   the two baselines equal an independent count of the seed
          accept     deliverables/purchasing/acceptance-test.md passes `practical accept`; a vague copy is refused with six rules not met; a copy
                     that promises is refused
          plan       deliverables/purchasing/plan-12h.md passes `practical plan`; a copy with one hour fewer is refused
optional  feed       (optional) the changed-feed fault turns every record into a held record and `off` puts it back
          score      (optional) deliverables/purchasing/self-assessment.md passes `practical score`
refusals  (optional) needs no service: a self-assessment with points above a maximum, one with a yes to a correction question, and a plan of
                     eleven hours are each refused with the command's own message; the reference copies pass; only a temp folder is written

The core and optional checks need the practice ERP (8612). Your own files under deliverables/ are read, never changed. Exit 0 pass, 1 fail,
2 cannot tell. The last line is PASS m23-..., FAIL m23-...: ... or SKIP m23-...: ...
--root DIR checks the app in DIR/app (and the files in DIR/deliverables and DIR/packs) instead of this folder.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fieldkit import services  # noqa: E402

FINAL = {"core": "m23-capstone", "optional": "m23-optional", "refusals": "m23-refusals"}
D = Path("deliverables") / "purchasing"
PURE_TESTS = ("app/tests/test_practical_accept.py", "app/tests/test_practical_plan.py", "app/tests/test_practical_measures.py",
              "app/tests/test_practical_score.py")
VAGUE = """# Acceptance test

## Decision to improve
Buying

## Measure
Fewer stockouts

## Pass condition
It works better than now

## Unit of measure
Pieces

## Budget limit
Enough to run the plant
"""
QUESTIONS = (("imran", "How is it going?"), ("imran", "What decision costs you the most?"),
             ("imran", "What unit do you count quantities in when you order?"), ("imran", "What is your spending limit?"))


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m23check-"))
        base = {k: os.environ[k] for k in ("HOME", "PATH", "TERM", "LANG") if k in os.environ}
        self.env = {**base, "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1", "FDE_LAB_ROOT": str(root),
                    "ERP_BASE_URL": f"http://127.0.0.1:{services.port_of('erp')}"}

    def run(self, *args: str, cwd: Path | None = None, timeout: int = 300, **extra) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=cwd or self.root, env={**self.env, **extra}, capture_output=True, text=True, timeout=timeout)

    def practical(self, *args: str, cwd: Path | None = None, **extra) -> subprocess.CompletedProcess:
        return self.run("-m", "app.practical", *args, cwd=cwd, **extra)

    def probe(self, code: str):
        p = self.run("-c", "import json\n" + code)
        try:
            return json.loads(p.stdout) if p.returncode == 0 else None
        except ValueError:
            return None

    def scratch(self, name: str) -> Path:
        d = self.tmp / name
        (d / D).mkdir(parents=True)
        return d


def last(p: subprocess.CompletedProcess) -> str:
    lines = (p.stdout.strip() or p.stderr.strip()).splitlines()
    return lines[-1] if lines else f"exit {p.returncode} with no output"


def clean(text: str) -> bool:
    return "Traceback" not in text and text.endswith("\n") and all(l == l.rstrip() for l in text.splitlines())


def seeds(e: Env) -> dict | None:
    return e.probe("from mocks.erp import seed\npos = seed.purchase_orders()\n"
                   "print(json.dumps({'items': len(seed.items()), 'snapshots': len(seed.snapshots()), 'orders': len(pos),"
                   " 'distinct': len({(p['po_id'], p['updated_at']) for p in pos}), 'stockout': seed.stockout_item_days(),"
                   " 'expedited': seed.expedited_orders(), 'first': pos[0]['po_id'], 'fields': len(pos[0])}))")


# --- core ---------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", *PURE_TESTS, "-q", "-p", "no:cacheprovider", timeout=600)
    return None if p.returncode == 0 else f"the tests fail ({last(p)})"


def part_erp(e: Env) -> str | None:
    s = seeds(e)
    if s is None:
        return "the seed of the practice ERP could not be read"
    got = e.probe("from app.practical import data\n"
                  "print(json.dumps({'items': len(data.fetch_all('/items')[0]), 'snapshots': len(data.fetch_all('/inventory-snapshots')[0]),"
                  " 'orders': len(data.fetch_all('/purchase-orders')[0]), 'buy': data.status_of('POST', '/purchase-orders'),"
                  " 'notoken': data.status_of('GET', '/items', with_token=False)}))")
    if got is None:
        return "the practice ERP did not answer the way the practical reads it (is `make m23-mocks` running?)"
    for k in ("items", "snapshots", "orders"):
        if got[k] != s[k]:
            return f"the ERP sent {got[k]} {k}, the seed has {s[k]}"
    if got["buy"] != 405:
        return f"an attempt to buy was answered {got['buy']}, not 405"
    if got["notoken"] != 401:
        return f"a request with no token was answered {got['notoken']}, not 401"
    return None


def part_interview(e: Env) -> str | None:
    lab = e.tmp / "interview"
    shutil.copytree(e.root / "packs" / "purchasing", lab / "packs" / "purchasing")
    env = {"FDE_LAB_ROOT": str(lab), "FDE_NOW": "2026-12-14T06:00:00Z"}

    def ask(person: str, question: str):
        return e.run("-c", f"import sys; from fieldkit.cli import main; sys.exit(main(['ask', 'purchasing', {person!r}, {question!r}]))", **env)
    ask(*QUESTIONS[0])
    p = e.practical("facts", **env)
    if p.returncode != 1 or "no fact about Imran found yet" not in p.stdout:
        return f"a vague question should reveal nothing, and `facts` should say so: {last(p)}"
    for person, question in QUESTIONS[1:]:
        if ask(person, question).returncode != 0:
            return f"fde ask failed for: {question}"
    p = e.practical("facts", **env)
    found = re.findall(r"^(\w+)\s{2,}", p.stdout, re.M)
    if p.returncode != 0 or [f for f in found if f not in ("fact",)] != ["decision", "units", "budget"] or "3 of 7 facts" not in p.stdout:
        return f"three specific questions should reveal decision, units and budget and nothing else: {last(p)}"
    return None


def part_profile(e: Env) -> str | None:
    f = e.root / D / "profiles" / "erp.toml"
    if not f.is_file():
        return "deliverables/purchasing/profiles/erp.toml is not there (uv run python -m app.practical init)"
    p = e.practical("profile", "erp")
    if p.returncode != 0 or not last(p).startswith("PASS practical-profile: erp: 26 settings"):
        return f"the profile does not pass: {last(p)}"
    if not re.search(r"^setting\s{2,}value\s{2,}check$", p.stdout, re.M) or not clean(p.stdout):
        return "`practical profile` should print a table with the header row setting, value, check and no trailing space"
    d = e.scratch("starter")
    (d / D / "profiles").mkdir(parents=True)
    shutil.copyfile(e.root / "app" / "practical" / "erp.template.toml", d / D / "profiles" / "erp.toml")
    p = e.practical("profile", "erp", cwd=d)
    if p.returncode != 1 or "FAIL practical-profile: erp has 16 blank settings" not in p.stdout:
        return f"the starter should fail with exactly 16 blank settings: {last(p)}"
    return None


def part_contract(e: Env) -> str | None:
    if not (e.root / D / "profiles" / "erp.toml").is_file():
        return "deliverables/purchasing/profiles/erp.toml is not there, so the six contract tests cannot run for the ERP"
    p = e.run("-m", "pytest", "app/tests/test_practical_contract.py", "--tb=no", "-p", "no:cacheprovider", timeout=600)
    return None if p.returncode == 0 and re.search(r"\b6 passed\b", p.stdout) else f"the contract tests do not pass for the third source ({last(p)})"


def part_run(e: Env) -> str | None:
    s = seeds(e)
    if s is None:
        return "the seed of the practice ERP could not be read"
    p = e.practical("run", "erp")
    if p.returncode != 0:
        return f"`practical run erp` fails: {last(p)}"
    want = {"source_count": s["orders"], "mapped": s["distinct"], "repeats": s["orders"] - s["distinct"], "held": 0}
    for k, v in want.items():
        m = re.search(rf"^\s*{k}\s+(\d+)\b", p.stdout, re.M)
        if not m or int(m.group(1)) != v:
            return f"{k} should be {v}: {m.group(0).strip() if m else 'not printed'}"
    if "numbers add up: yes" not in p.stdout or f"first record   {s['first']}" not in p.stdout:
        return "the numbers should add up and the first record should be " + s["first"]
    q = e.practical("limits")
    if q.returncode != 0 or "Reuse stops here: 4 of " not in q.stdout or "qty, unit, promised_date, expedited" not in q.stdout or not clean(q.stdout):
        return f"`practical limits` should name the four fields that do not reach the canonical record: {last(q)}"
    return None


def part_baseline(e: Env) -> str | None:
    s = seeds(e)
    p = e.practical("baseline")
    if s is None or p.returncode != 0:
        return f"`practical baseline` fails: {last(p)}"
    for name, key in (("stockout item-days", "stockout"), ("expedited purchase orders", "expedited")):
        if not re.search(rf"^{name}\s+{s[key]}\s", p.stdout, re.M):
            return f"the baseline of {name} should be {s[key]}"
    return None


def part_accept(e: Env) -> str | None:
    if not (e.root / D / "acceptance-test.md").is_file():
        return "deliverables/purchasing/acceptance-test.md is not there (uv run fde doc new acceptance-test purchasing)"
    p = e.practical("accept")
    if p.returncode != 0 or not last(p).startswith("PASS practical-accept: 8 of 8 rules met"):
        return f"the acceptance test does not pass: {last(p)}"
    d = e.scratch("vague")
    (d / D / "acceptance-test.md").write_text(VAGUE, encoding="utf-8")
    p = e.practical("accept", cwd=d)
    if p.returncode != 1 or "FAIL practical-accept: 6 of 8 rules not met" not in p.stdout:
        return f"a vague acceptance test should be refused with six rules not met: {last(p)}"
    d = e.scratch("promise")
    text = (e.root / D / "acceptance-test.md").read_text(encoding="utf-8")
    (d / D / "acceptance-test.md").write_text(text + "\nThis will eliminate stockouts.\n", encoding="utf-8")
    p = e.practical("accept", cwd=d)
    if p.returncode != 1 or not re.search(r"^promise\s+not met", p.stdout, re.M):
        return f"a promise should be refused by the promise rule: {last(p)}"
    return None


def one_hour_less(text: str) -> str:
    out, done = [], False
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not done and line.strip().startswith("|") and len(cells) == 4 and cells[3].isdigit() and int(cells[3]) > 0 and cells[0].lower() != "hours":
            line = line.rsplit(cells[3], 1)[0] + str(int(cells[3]) - 1) + line.rsplit(cells[3], 1)[1]
            done = True
        out.append(line)
    return "\n".join(out) + "\n"


def part_plan(e: Env) -> str | None:
    f = e.root / D / "plan-12h.md"
    if not f.is_file():
        return "deliverables/purchasing/plan-12h.md is not there (uv run fde doc new plan-12h purchasing)"
    p = e.practical("plan")
    if p.returncode != 0 or not last(p).startswith("PASS practical-plan: 5 blocks") or not clean(p.stdout):
        return f"the plan does not pass: {last(p)}"
    d = e.scratch("plan11")
    (d / D / "plan-12h.md").write_text(one_hour_less(f.read_text(encoding="utf-8")), encoding="utf-8")
    p = e.practical("plan", cwd=d)
    if p.returncode != 1 or "add up to 11, not 12" not in p.stdout:
        return f"a plan of eleven hours should be refused: {last(p)}"
    return None


CORE = (("tests", part_tests), ("erp", part_erp), ("interview", part_interview), ("profile", part_profile), ("contract", part_contract),
        ("run", part_run), ("baseline", part_baseline), ("accept", part_accept), ("plan", part_plan))


# --- optional -----------------------------------------------------------------------------------------------

def part_feed(e: Env) -> str | None:
    try:
        p = e.run("-c", "import sys; from fieldkit.cli import main; sys.exit(main(['fault', 'erp', 'schema_change']))")
        if p.returncode != 0:
            return f"`fde fault erp schema_change` fails: {last(p)}"
        q = e.practical("run", "erp")
        if not re.search(r"^\s*held\s+35\b.*missing_field 35", q.stdout, re.M) or "numbers add up: yes" not in q.stdout:
            return f"with the changed feed every record should be held back as missing_field and the numbers should add up: {last(q)}"
    finally:
        e.run("-c", "import sys; from fieldkit.cli import main; sys.exit(main(['fault', 'erp', 'off']))")
    q = e.practical("run", "erp")
    if q.returncode != 0 or not re.search(r"^\s*held\s+0\b", q.stdout, re.M):
        return f"after `off` nothing should be held back: {last(q)}"
    return None


def part_score(e: Env) -> str | None:
    if not (e.root / D / "self-assessment.md").is_file():
        return "deliverables/purchasing/self-assessment.md is not there (uv run fde doc new self-assessment purchasing)"
    p = e.practical("score")
    if p.returncode != 0 or "PASS practical-score" not in p.stdout or not clean(p.stdout):
        return f"the self-assessment does not pass: {last(p)}"
    return None


OPTIONAL = (("feed", part_feed), ("score", part_score))


# --- refusals -----------------------------------------------------------------------------------------------

def part_refusals(e: Env) -> str | None:
    ref = e.root / D
    for name in ("self-assessment.md", "plan-12h.md"):
        if not (ref / name).is_file():
            return f"{(D / name).as_posix()} is not there"
    score_text = (ref / "self-assessment.md").read_text(encoding="utf-8")
    plan_text = (ref / "plan-12h.md").read_text(encoding="utf-8")
    above = re.sub(r"\| \d+ \|", "| 99 |", score_text, count=1)
    cases = (("score", "self-assessment.md", above, "above the maximum"),
             ("score", "self-assessment.md", score_text.replace("Fabricated results: no", "Fabricated results: yes"), "needs correction and reassessment"),
             ("plan", "plan-12h.md", one_hour_less(plan_text), "add up to 11, not 12"))
    for i, (cmd, name, text, message) in enumerate(cases):
        d = e.scratch(f"refusal{i}")
        (d / D / name).write_text(text, encoding="utf-8")
        p = e.practical(cmd, cwd=d)
        if p.returncode != 1 or message not in p.stdout:
            return f"a copy of {name} should be refused with `{message}`: {last(p)}"
    return None


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a, _ = ap.parse_known_args(argv)
    except SystemExit:
        print("SKIP m23-capstone: usage: check_m23.py [core|optional|refusals] [--root DIR]")
        return 2
    if a.which not in FINAL:
        print("SKIP m23-capstone: use core, optional or refusals")
        return 2
    final, root = FINAL[a.which], Path(a.root).resolve()
    if not (root / "app" / "practical").is_dir():
        print(f"SKIP {final}: there is no app/practical in {root}")
        return 2
    if a.which != "refusals" and not services.reachable("erp"):
        print(f"SKIP {final}: not running: erp (start it with: make m23-mocks)")
        return 2
    e = Env(root)
    failed: list[str] = []
    try:
        parts = {"core": CORE, "optional": OPTIONAL, "refusals": (("refusals", part_refusals),)}[a.which]
        for name, fn in parts:
            why = fn(e)
            if why is None:
                print(f"PASS m23-{name}")
            else:
                print(f"FAIL m23-{name}: {why}")
                failed.append(name)
    finally:
        services.send_fault("erp", "off") if a.which != "refusals" and services.reachable("erp") else None
        shutil.rmtree(e.tmp, ignore_errors=True)
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
