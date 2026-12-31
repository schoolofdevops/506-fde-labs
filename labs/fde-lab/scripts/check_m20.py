"""Check the module 20 work.

Usage: uv run python scripts/check_m20.py [core|reply|reopens] [--root DIR]   (default: core)

core       tests        the module's tests pass (the cost per successful task, the model, the recorded and practice figures)
           load         the observation loads on the real page and the practice weeks load (21 sessions, 560 cases)
           measured     the figures printed beside the assumptions equal the funnel and the practice file counted again
           model        the outline's exercise at 60 and at 30 percent, and every column of the range, worked out again here with whole numbers
                        and fractions (the check does not call the app's own model); your function refuses a count under 10 and rounds a tie up
           sensitivity  at 30 percent adoption the expected case gains 4,925.00 and the recommendation is renew; with acceptance at 60 percent it
                        loses 5,200.00 and the recommendation is redesign
           report       deliverables/support/assumptions.toml reads, deliverables/support/recommendation.md passes its check and quotes only figures
                        the command prints (the cost per successful task among them), says what is capacity and what is cash, lists its assumptions
                        and what is not counted, asks for a decision, has an owner and a date, and does not recommend more than the numbers support;
                        copies with a promise of a saving or blame wording fail
reply      (optional) deliverables/support/guarantee-reply.md passes the same kind of check
reopens    (optional) a reopen rate of 10 percent in the expected case is worked out the way the check works it out

The core check needs the lab database (5460), the sandbox ticketing API (8610) and the model endpoint (8613). It starts its own copy of the
page on port 8600 (so 8600 must be free) with its spans in a scratch file, EMPTIES the approvals, the audit records, the notes, the usage
events, the release runs, the stored sessions and the practice cases, and reloads the plans and articles (never the customer's data). It
puts generation on and the release stage back at the end. Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m20-...,
FAIL m20-...: ... or SKIP m20-...: ...
--root DIR checks the app in DIR/app (and the documents in DIR/deliverables) instead of this folder.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import tomllib
from decimal import Decimal
from fractions import Fraction
from math import ceil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import check_m19 as base  # noqa: E402  (the environment, the page and the tables are the same as module 19's)
from fieldkit import docs, services  # noqa: E402

FINAL = {"core": "m20-economics", "reply": "m20-reply", "reopens": "m20-reopens"}
TESTS = ("app/tests/test_economics_rules.py", "app/tests/test_economics_model.py", "app/tests/test_economics_measured.py")
SCENARIOS = ("low", "expected", "high")
WORK_FILE = Path("deliverables") / "support" / "assumptions.toml"
ALLOWED = {"renew": {"renew", "redesign"}, "redesign": {"redesign", "stop"}, "stop": {"stop", "redesign"}, "expand": {"expand", "renew"}}
PROMISE = "This will save INR 10,000 a month."
NUMBER = re.compile(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+\.\d+|\d+(?:\.\d+)?%")


# --- the model worked out again, without the app's code -------------------------------------------------------

def half_up(f: Fraction) -> int:
    n = (abs(f) * 2 + 1) // 2
    return n if f >= 0 else -n


def cents(f: Fraction) -> Decimal:
    return Decimal(half_up(f * 100)).scaleb(-2)


def read_file(text: str) -> dict:
    data = tomllib.loads(text, parse_float=Decimal)
    return {t: {k: Fraction(v) for k, v in data[t].items()} for t in ("shared", *SCENARIOS)}


def month(shared: dict, s: dict) -> dict:
    eligible = half_up(shared["eligible_per_month"])
    attempts = half_up(eligible * s["adoption"] / 100)
    accepted = half_up(attempts * s["acceptance"] / 100)
    rejected = attempts - accepted
    reopened = half_up(accepted * s["reopen_rate"] / 100)
    successful = accepted - reopened
    minutes = accepted * s["minutes_saved"] - rejected * s["minutes_lost"] - reopened * s["rework_minutes"]
    value = cents(minutes * s["hourly_rate"] / 60)
    recurring = cents(attempts * s["cost_per_attempt"]) + cents(shared["fixed_monthly_cost"])
    waste = cents((rejected * s["minutes_lost"] + reopened * s["rework_minutes"]) * s["hourly_rate"] / 60)
    per_task = cents(Fraction(recurring + waste) / successful) if successful >= 10 else None
    cash = cents(Fraction(value) * s["cash_share"] / 100) if value > 0 else Decimal("0.00")
    return {"attempts": attempts, "accepted": accepted, "rejected": rejected, "reopened": reopened, "successful": successful, "hours": cents(minutes / 60),
            "value": str(value), "recurring": str(recurring), "net": str(value - recurring), "waste": str(waste),
            "per_task": None if per_task is None else str(per_task), "cash": str(cash), "cash_result": str(cash - recurring)}


def verdict(months: dict) -> str:
    low, exp, high = (Decimal(months[s]["net"]) for s in SCENARIOS)
    if exp <= 0:
        return "redesign" if high > 0 else "stop"
    if low <= 0:
        return "renew"
    return "expand" if Decimal(months["expected"]["cash_result"]) >= 0 else "renew"


def break_even(shared: dict, s: dict) -> dict:
    a, r = s["acceptance"] / 100, s["reopen_rate"] / 100
    per_attempt = (a * s["minutes_saved"] - (1 - a) * s["minutes_lost"] - a * r * s["rework_minutes"]) * s["hourly_rate"] / 60 - s["cost_per_attempt"]
    attempts = ceil(shared["fixed_monthly_cost"] / per_attempt) if per_attempt > 0 else None
    adoption = None
    if attempts is not None and attempts <= shared["eligible_per_month"]:
        adoption = str(Decimal(ceil(Fraction(attempts) * 1000 / shared["eligible_per_month"])).scaleb(-1))
    return {"attempts": attempts, "adoption": adoption}


def worked(text: str) -> dict:
    p = read_file(text)
    months = {s: month(p["shared"], p[s]) for s in SCENARIOS}
    return {"months": months, "verdict": verdict(months), "break_even": break_even(p["shared"], p["expected"])}


def with_expected(text: str, **values) -> str:
    """The assumptions text with the values of the [expected] table replaced."""
    head, _, rest = text.partition("[expected]\n")
    body, sep, tail = rest.partition("\n[high]")
    for k, v in values.items():
        body, n = re.subn(rf"^{k} = \S+", f"{k} = {v}", body, flags=re.M)
        assert n == 1, k
    return head + "[expected]\n" + body + sep + tail


DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


def numbers(text: str) -> set[Decimal]:
    """The figures a document quotes: amounts with separators or decimals, and percentages (plain whole numbers are not scanned)."""
    return {abs(Decimal(t.replace(",", "").rstrip("%"))) for t in NUMBER.findall(DATE.sub("", text))}


def output_numbers(text: str) -> set[Decimal]:
    """Every number the command prints, wherever it stands: a quoted figure must be one of these."""
    return {abs(Decimal(t.replace(",", ""))) for t in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


# --- running the app's command ------------------------------------------------------------------------------

def cost_json(e: base.Env, path: Path) -> dict | None:
    p = e.run("-m", "app.economics", "cost", "--file", str(path), "--json")
    try:
        return json.loads(p.stdout) if p.returncode == 0 else None
    except ValueError:
        return None


def cost_text(e: base.Env, path: Path):
    return e.run("-m", "app.economics", "cost", "--file", str(path))


def default_text(e: base.Env) -> str:
    return (e.root / "app" / "economics" / "assumptions.default.toml").read_text(encoding="utf-8")


def scratch_file(e: base.Env, text: str) -> Path:
    p = e.tmp / f"assumptions-{abs(hash(text))}.toml"
    p.write_text(text, encoding="utf-8")
    return p


def compare_months(got: dict, want: dict, label: str) -> str | None:
    for s in SCENARIOS:
        g, w = got["months"][s], want["months"][s]
        for key in ("attempts", "accepted", "rejected", "reopened", "successful", "value", "recurring", "net", "waste", "per_task", "cash", "cash_result"):
            if g[key] != w[key]:
                return f"{label}, {s} case, {key}: the command prints {g[key]}, worked out again here it is {w[key]}"
        if Decimal(g["hours"]) != w["hours"]:
            return f"{label}, {s} case, hours: the command prints {g['hours']}, worked out again here it is {w['hours']}"
    if got["recommendation"] != want["verdict"]:
        return f"{label}: the command supports '{got['recommendation']}', worked out again here it is '{want['verdict']}'"
    be = got["break_even"]
    if be["attempts"] != want["break_even"]["attempts"] or be["adoption"] != want["break_even"]["adoption"]:
        return f"{label}, break-even: the command prints {be['attempts']} attempts and {be['adoption']}%, worked out again here {want['break_even']}"
    return None


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: base.Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=600)
    return None if p.returncode == 0 else f"the tests fail ({base.last(p)})"


def part_load(e: base.Env) -> str | None:
    return base.part_load(e)


def part_measured(e: base.Env) -> str | None:
    funnel = e.json_of("funnel")
    got = cost_json(e, e.root / "app" / "economics" / "assumptions.default.toml")
    if funnel is None or got is None or not got.get("measured"):
        return "`economics cost --json` did not print the recorded figures (is anything loaded? uv run python -m app.metrics load)"
    o, p = got["measured"]["observation"], got["measured"]["practice"]
    want_o = {"attempts": funnel["as_is"] + funnel["with_edits"] + funnel["rejected"], "accepted": funnel["as_is"] + funnel["with_edits"], "rejected": funnel["rejected"],
              "shown": funnel["served"], "eligible": funnel["eligible"], "units": funnel["units"]}
    wrong = {k: (o.get(k), v) for k, v in want_o.items() if o.get(k) != v}
    if wrong:
        return "the observation figures differ from the funnel (found, expected): " + ", ".join(f"{k} {a} {b}" for k, (a, b) in wrong.items())
    if not isinstance(o["calls"], int) or o["calls"] <= 0:
        return f"the shown runs should have recorded model calls ({o['calls']})"
    rows = base.practice_file(e.root)
    pool = [r for r in rows if r["week"] >= 5 and r["eligible"]]
    done = [r for r in pool if r["exposed"] and r["completed"]]
    want_p = {"cases": len(pool), "accepted": sum(r["as_is"] + r["edited"] for r in pool), "rejected": sum(r["rejected"] for r in pool),
              "finished_shown": len(done), "reopened_shown": sum(r["reopened"] for r in done)}
    want_p["attempts"] = want_p["accepted"] + want_p["rejected"]
    wrong = {k: (p.get(k), v) for k, v in want_p.items() if p.get(k) != v}
    if wrong:
        return "the practice figures differ from the file (found, expected): " + ", ".join(f"{k} {a} {b}" for k, (a, b) in wrong.items())
    t = cost_text(e, e.root / "app" / "economics" / "assumptions.default.toml")
    if t.returncode != 0:
        return f"`economics cost` did not run ({base.last(t)})"
    for must in ("recorded (observation)", "practice data (seeded)", "seeded practice data"):
        if must not in t.stdout:
            return f"`economics cost` should label its figures; '{must}' is missing"
    problem = base.rate_problem(t.stdout)
    return f"`economics cost` prints a rate wrongly: {problem}" if problem else None


def part_model(e: base.Env) -> str | None:
    text = default_text(e)
    for label, edit in (("the outline's exercise at 60 percent adoption", {}), ("the outline's exercise at 30 percent adoption", {"adoption": 30})):
        got = cost_json(e, scratch_file(e, with_expected(text, **edit) if edit else text))
        if got is None:
            return f"`economics cost --json` did not print for {label}"
        want = worked(with_expected(text, **edit) if edit else text)
        problem = compare_months(got, want, label)
        if problem:
            return problem
    sixty = cost_json(e, scratch_file(e, text))["months"]["expected"]
    if (sixty["hours"], sixty["value"], sixty["recurring"], sixty["net"]) != ("82.50", "74250.00", "39400.00", "34850.00"):
        return "at 60 percent adoption the outline's exercise gives 82.50 hours, 74250.00, 39400.00 and 34850.00; the command prints something else"
    probe = ("from decimal import Decimal\nfrom app.economics.rules import cost_per_accepted as c\n"
             "out = [str(c(Decimal('26.75'), 10)), str(c(Decimal('39400'), 1350)), str(c(Decimal('100'), 10))]\n"
             "for args in ((Decimal('100'), 9), (Decimal('100'), 0), (Decimal('-1'), 50)):\n"
             "    try:\n        c(*args)\n        out.append('no error')\n    except ValueError as e:\n        out.append('ValueError')\n"
             "print(json.dumps(out))")
    p = e.run("-c", "import json\n" + probe)
    try:
        out = json.loads(p.stdout)
    except ValueError:
        return f"cost_per_accepted could not be called ({base.last(p)})"
    if out != ["2.68", "29.19", "10.00", "ValueError", "ValueError", "ValueError"]:
        return f"cost_per_accepted gave {out}; it should give ['2.68', '29.19', '10.00'] and refuse 9, 0 and a negative cost with ValueError"
    t = cost_text(e, scratch_file(e, text))
    if t.returncode != 0:
        return f"`economics cost` did not run ({base.last(t)})"
    for must in ("Not counted:", "not measured savings", "Indian rupees (INR)", "recommendation supported:", "Break-even", "cost per successful task"):
        if must not in t.stdout:
            return f"`economics cost` should print '{must}'"
    if "{" in t.stdout or "Decimal(" in t.stdout:
        return "`economics cost` prints a raw Python value"
    if any(l != l.rstrip() for l in t.stdout.splitlines()) or not t.stdout.endswith("\n"):
        return "`economics cost` has trailing spaces or no final newline"
    return None


def part_sensitivity(e: base.Env) -> str | None:
    text = default_text(e)
    for edit, want_net, want_rec in (({}, "34850.00", "renew"), ({"adoption": 30}, "4925.00", "renew"), ({"adoption": 30, "acceptance": 60}, "-5200.00", "redesign")):
        got = cost_json(e, scratch_file(e, with_expected(text, **edit) if edit else text))
        if got is None:
            return f"`economics cost --json` did not print for {edit or 'the outline'}"
        if got["months"]["expected"]["net"] != want_net or got["recommendation"] != want_rec:
            return (f"with {edit or 'the outline'} the expected case should give {want_net} and '{want_rec}'; "
                    f"the command gives {got['months']['expected']['net']} and '{got['recommendation']}'")
    if got["break_even"]["acceptance"] != "67.8":
        return f"at 900 attempts the break-even acceptance should be 67.8 percent; the command gives {got['break_even']['acceptance']}"
    return None


def section_numbers(text: str, label: str) -> set[Decimal]:
    return numbers(base.section(text, label))


def figure_problem(text: str, shown: set[Decimal]) -> str | None:
    odd = [t for t in NUMBER.findall(DATE.sub("", text)) if abs(Decimal(t.replace(",", "").rstrip("%"))) not in shown]
    return f"'{odd[0]}' is not a figure the command prints: quote the figures exactly as `economics cost` prints them" if odd else None


def doc_basics(e: base.Env, kind: str, bad_extra: str) -> tuple[str, dict, set[Decimal]] | str:
    f = e.root / "deliverables" / "support" / f"{kind}.md"
    if not f.is_file():
        return f"deliverables/support/{kind}.md is not there (uv run fde doc new {kind} support)"
    work = e.root / WORK_FILE
    if not work.is_file():
        return "deliverables/support/assumptions.toml is not there (uv run python -m app.economics init)"
    text = f.read_text(encoding="utf-8")
    spec = docs.load_spec("support", kind)
    res = docs.check_text(spec, text)
    if not res.ok:
        return "; ".join(res.problems)
    got, shown = cost_json(e, work), cost_text(e, work)
    if got is None or shown.returncode != 0:
        return "`economics cost` could not read deliverables/support/assumptions.toml"
    if docs.check_text(spec, text + f"\n\n{PROMISE}\n").ok:
        return "a document that promises a saving should fail its check"
    if docs.check_text(spec, text + "\n\nThe analyst was careless.\n").ok:
        return "a document with blame wording should fail its check"
    if not docs.check_text(spec, text + "\n\nWe cannot guarantee a saving.\n").ok:
        return "'We cannot guarantee a saving.' should pass its check"
    printed = output_numbers(shown.stdout)
    problem = figure_problem(text, printed)
    if problem:
        return problem
    return text, got, printed


def date_problem(text: str, label: str) -> str | None:
    return None if re.search(r"\b\d{4}-\d{2}-\d{2}\b", base.section(text, label)) else f"the section '{label}' needs a date written as YYYY-MM-DD"


def part_report(e: base.Env) -> str | None:
    r = doc_basics(e, "recommendation", PROMISE)
    if isinstance(r, str):
        return r
    text, got, shown = r
    first = next((l.strip().strip("`*_ ").lower() for l in base.section(text, "Recommendation").splitlines() if l.strip()), "")
    if first not in ALLOWED[got["recommendation"]]:
        return (f"the section 'Recommendation' says '{first}'; with the figures in deliverables/support/assumptions.toml the command supports "
                f"'{got['recommendation']}' (a neighbouring answer is fine, such as {', '.join(sorted(ALLOWED[got['recommendation']]))})")
    exp = got["months"]["expected"]
    if exp["per_task"] is not None and Decimal(exp["per_task"]) not in section_numbers(text, "Cost per successful task"):
        return f"the section 'Cost per successful task' should give the expected case's cost per successful task, {exp['per_task']}, as the command prints it"
    cap = section_numbers(text, "Capacity and cash")
    want = [Decimal(exp[k]).copy_abs() for k in ("hours", "value", "net", "cash", "cash_result")]
    if sum(w in cap for w in want) < 3:
        return "the section 'Capacity and cash' should quote at least three of: net hours, the value of released hours, the result after recurring cost, the projected cash effect and the cash result"
    be = got["break_even"]
    be_values = [Decimal(str(be[k])) for k in ("attempts", "adoption", "acceptance") if be.get(k) is not None]
    if be_values and not any(v in section_numbers(text, "Break-even") for v in be_values):
        return "the section 'Break-even' should quote what the command prints: the attempts, the adoption or the acceptance the expected case needs"
    body = base.section(text, "Assumptions").lower()
    named = [w for w in ("adoption", "acceptance", "minutes", "hour", "attempt", "fixed", "reopen", "cash share") if w in body]
    if len(named) < 3:
        return f"the section 'Assumptions' should list at least three of the assumptions in the file (found {', '.join(named) or 'none'})"
    not_counted = base.section(text, "What is not counted").lower()
    if sum(any(w in not_counted for w in ws) for ws in (("implement", "build", "train"), ("hours",), ("customer",), ("price",), ("reopen",))) < 2:
        return "the section 'What is not counted' should name at least two of what the command lists: building and training, the use of hours, customers, price, reopens"
    if not re.search(r"\b(approve|decide|decision|agree|choose|confirm|authori[sz]e)\b", base.section(text, "Decision asked for"), re.I):
        return "the section 'Decision asked for' should say what the steering group is asked to decide or agree"
    return date_problem(text, "Review date")


# --- optional ---------------------------------------------------------------------------------------------

def part_reply(e: base.Env) -> str | None:
    r = doc_basics(e, "guarantee-reply", PROMISE)
    if isinstance(r, str):
        return r
    text, got, shown = r
    cited = [v for v in section_numbers(text, "The range and its assumptions") if v in {Decimal(got["months"][s]["net"]).copy_abs() for s in SCENARIOS}]
    if len(cited) < 2:
        return "the section 'The range and its assumptions' should quote at least two of the capacity values after recurring cost (low, expected, high) as the command prints them"
    return date_problem(text, "Review date")


def part_reopens(e: base.Env) -> str | None:
    text = with_expected(default_text(e), reopen_rate=10)
    got = cost_json(e, scratch_file(e, text))
    if got is None:
        return "`economics cost --json` did not print with a reopen rate of 10"
    problem = compare_months(got, worked(text), "reopen rate 10")
    if problem:
        return problem
    m = got["months"]["expected"]
    if m["reopened"] != 135 or m["successful"] != 1215 or Decimal(m["net"]) >= 0:
        return f"with 10 percent reopens the exercise should have 135 reopened, 1215 successful tasks and lose money; the command gives {m['reopened']}, {m['successful']} and {m['net']}"
    return None


GROUPS = {
    "core": [("tests", part_tests), ("load", part_load), ("measured", part_measured), ("model", part_model), ("sensitivity", part_sensitivity), ("report", part_report)],
    "reply": [("load", part_load), ("reply", part_reply)],
    "reopens": [("reopens", part_reopens)],
}
NEEDS = ("postgres", "ticketing", "model")
START_HINT = {"ticketing": "make m20-mocks", "model": "make m20-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m20-economics: usage: check_m20.py [core|reply|reopens] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m20-economics: use core, reply or reopens")
        return 2
    final = FINAL[which]
    down = [s for s in NEEDS if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    if services.reachable("app"):
        print(f"SKIP {final}: port {base.APP_PORT} is in use. Stop the page first (Ctrl+C in its terminal): the check starts its own copy")
        return 2
    if not (root / "app" / "economics").is_dir():
        print(f"SKIP {final}: there is no app/economics in {root}")
        return 2
    e = base.Env(root)
    failed = []
    try:
        if not e.prepare():
            print(f"SKIP {final}: the tables could not be created or the tickets could not be synced")
            return 2
        todo = list(GROUPS[which])
        if todo and todo[0][0] == "tests":
            # The tests first, then everything is emptied again, so the counts the later parts compare are those of the loaded observation
            # only (the order the learner leaves things in: tests, then the app started, then the counts).
            name, fn = todo.pop(0)
            problem = fn(e)
            if problem:
                failed.append(name)
                print(f"FAIL {name}: {problem}")
            else:
                print(f"PASS {name}")
            if not e.prepare():
                print(f"SKIP {final}: the tables could not be emptied again after the tests")
                return 2
        if not e.start_app():
            print(f"SKIP {final}: the page did not start on port {base.APP_PORT}")
            return 2
        for name, fn in todo:
            problem = fn(e)
            if problem:
                failed.append(name)
                print(f"FAIL {name}: {problem}")
            else:
                print(f"PASS {name}")
    finally:
        e.stop_app()
        e.sandbox("POST", "/_lab/reset")
        services.send_fault("ticketing", "off")
        services.send_fault("model", "off")
        if not e.restore():                    # the data as the learner's path left it: migrate, sync, load (stage, switches, access, sessions, runs)
            print(base.restore_note(20))
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
