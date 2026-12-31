"""Check the module 12 work.

Usage: uv run python scripts/check_m12.py [core|review|holdout] [--root DIR]   (default: core)

core     the development set has common, rare and consequential cases with labels; the baseline and the candidate run on
         the same cases and the verdicts are the ones the labels give; the report adds up; the two failures of the
         baseline are in the regression set, the candidate passes them and the baseline does not; and the tests pass.
review   (optional) a second version of the development set (dev/v2) takes the reviewer's decision on the plan-entitlement
         ticket and leaves the reviewer's wrong evidence label out, and the comparison changes accordingly
holdout  (optional) the held-out set runs once under both systems and the candidate holds up

Every part needs the lab database (port 5460), the sandbox ticketing API (8610, for the sync) and the model endpoint with
recorded answers (8613). The check re-creates the module's tables and reloads the plans and articles (never the customer's
data) and syncs the 60 tickets. It does not start the page, and it never writes your cases.
Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m12-..., FAIL m12-...: ... or SKIP m12-...: ...
--root DIR checks the app in DIR/app and the files in DIR/evals instead of this folder.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fieldkit import services  # noqa: E402

TOKEN = "lab-sandbox-token-not-real"
FINAL = {"core": "m12-evals", "review": "m12-review", "holdout": "m12-holdout"}
TESTS = ("app/tests/test_eval_cases.py", "app/tests/test_eval_grade.py", "app/tests/test_eval_report.py",
         "app/tests/test_eval_systems.py", "app/tests/test_eval_regression.py")
# ticket -> (baseline verdict, candidate verdict) on the development set, with the labels the lab asks for
EXPECTED = {"TKT-48213": ("pass", "pass"), "TKT-44047": ("pass", "pass"), "TKT-44021": ("pass", "pass"),
            "TKT-44010": ("abstain", "abstain"), "TKT-44026": ("fail", "pass"), "TKT-48590": ("fail", "pass"),
            "TKT-44005": ("pass", "abstain")}
FAILURES = ("TKT-44026", "TKT-48590")


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m12check-"))
        base = {k: os.environ[k] for k in ("HOME", "PATH", "TERM", "LANG") if k in os.environ}
        self.last = ""
        self.env = {**base, "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1", "TICKETING_API_TOKEN": TOKEN,
                    "TICKETING_BASE_URL": f"http://127.0.0.1:{services.port_of('ticketing')}",
                    "APP_LOG_FILE": str(self.tmp / "app.log"),
                    "APP_DB_DSN": f"postgresql://lab:lab@127.0.0.1:{services.port_of('postgres')}/fde",
                    "MODEL_BASE_URL": f"http://127.0.0.1:{services.port_of('model')}/v1", "MODEL_API_KEY": "lab-model-key-not-real",
                    "MODEL_NAME": "recorded", "GENERATION_ENABLED": "on", "EXTERNAL_MODEL_CALLS": "on"}

    def run(self, *args: str, timeout: int = 120, **extra) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=self.root, env={**self.env, **extra}, capture_output=True, text=True, timeout=timeout)

    def prepare(self) -> bool:
        """Tables, plans, articles and past resolutions loaded, both switches on, all 60 tickets synced."""
        services.send_fault("ticketing", "off")
        services.send_fault("model", "off")
        steps = [("-m", "app.connector", "migrate"), ("-m", "app.evidence", "migrate"), ("-m", "app.ai", "migrate"),
                 ("-m", "app.connector", "sync", "--full")]
        # a busy laptop can be slow to connect to the database: give each step three tries
        return all(any(self.run(*s).returncode == 0 for _ in range(3)) for s in steps)

    def evals(self, *args: str) -> subprocess.CompletedProcess:
        return self.run("-m", "app.evals", *args)

    def compared(self, name: str) -> dict | None:
        p = self.evals("compare", name, "--json")
        self.last = p.stdout + p.stderr
        try:
            return json.loads(p.stdout)
        except ValueError:
            return None


def unwritten(e: Env) -> str:
    """Why the comparison did not run: a function the lab asks you to write, or something else."""
    line = next((l for l in e.last.splitlines() if "not written yet" in l), "")
    return line.removeprefix("FAIL evals: ") or "the comparison did not run (uv run python -m app.evals compare dev)"


def by_ticket(data: dict) -> dict[str, tuple[str, str]]:
    return {data["tickets"][cid]: (v["baseline"], v["candidate"]) for cid, v in data["verdicts"].items()}


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=400)
    tail = (p.stdout.strip().splitlines() or ["no output"])[-1]
    return None if p.returncode == 0 else f"the tests fail ({tail})"


def part_devset(e: Env) -> str | None:
    p = e.evals("cases", "dev")
    m = re.search(r"^dev v\d+: (\d+) cases \(common (\d+), rare (\d+), consequential (\d+)\)", p.stdout, re.M)
    if p.returncode != 0 or not m:
        return "the development set could not be read (uv run python -m app.evals cases dev)"
    n, common, rare, consequential = map(int, m.groups())
    if not (common and rare and consequential):
        missing = [k for k, v in (("common", common), ("rare", rare), ("consequential", consequential)) if not v]
        return "the development set has no " + " and no ".join(missing) + " case yet"
    tickets = set(re.findall(r"^c-\d{3}\s+(TKT-\d{5})", p.stdout, re.M))
    absent = [t for t in EXPECTED if t not in tickets]
    return None if not absent else f"the development set does not yet hold {', '.join(absent)} (label them with: uv run python -m app.evals label ...)"


def part_compare(e: Env) -> str | None:
    data = e.compared("dev")
    if data is None:
        return unwritten(e)
    got = by_ticket(data)
    for ticket, want in EXPECTED.items():
        if ticket not in got:
            return f"{ticket} is not in the development set"
        if got[ticket] != want:
            return (f"{ticket}: the baseline gets {got[ticket][0]} and the candidate {got[ticket][1]}, "
                    f"the labels in this lab give {want[0]} and {want[1]}: check the label of {ticket}")
    return None


def part_report(e: Env) -> str | None:
    data = e.compared("dev")
    if data is None:
        return unwritten(e)
    for system in ("baseline", "candidate"):
        report = data[system]
        total = report["all"]
        if total["n"] != data["cases"] or total["pass"] + total["fail"] + total["abstain"] != total["n"]:
            return f"the counts of the {system} do not add up to the number of cases"
        if sum(b["n"] for b in report["categories"].values()) != total["n"]:
            return f"the categories of the {system} do not add up to all cases"
        if not 0 < total["latency_ms_p50"] <= total["latency_ms_p95"]:
            return f"the {system}'s latency percentiles are not 0 < p50 <= p95"
        if total["pass"] and not isinstance(total["cost_per_accepted_task"], int):
            return f"the {system}'s cost per accepted task is missing"
    if data["candidate"]["all"]["fail"] != 0 or data["baseline"]["all"]["fail"] < 2:
        return "the baseline should fail two cases and the candidate none"
    return None


def part_regression(e: Env) -> str | None:
    path = e.root / "evals" / "regression"
    files = sorted(path.glob("v*/cases.jsonl")) if path.is_dir() else []
    if not files:
        return "there are no regression cases yet (uv run python -m app.evals promote <case id> --why \"...\")"
    rows = [json.loads(l) for l in files[-1].read_text(encoding="utf-8").splitlines() if l.strip()]
    tickets = {r["ticket_id"] for r in rows}
    if not set(FAILURES) <= tickets:
        return "the regression set does not hold both failures of the baseline (" + ", ".join(FAILURES) + ")"
    if not all(str(r.get("why", "")).strip() and r.get("from_case") for r in rows):
        return "a regression case has no `why` or no `from_case`"
    ok = e.evals("gate")
    if ok.returncode != 0 or "PASS evals-gate" not in ok.stdout:
        return "the candidate does not pass its own regression cases"
    bad = e.evals("gate", "--system", "baseline")
    if bad.returncode != 1 or "FAIL evals-gate" not in bad.stdout:
        return "the regression cases do not fail for the baseline: a test that cannot fail does not guard anything"
    return None


# --- optional ---------------------------------------------------------------------------------------------

def part_review(e: Env) -> str | None:
    versions = sorted((e.root / "evals" / "dev").glob("v*/cases.jsonl"), key=lambda p: int(p.parent.name[1:]))
    if len(versions) < 2:
        return "there is no second version of the development set (evals/dev/v2/cases.jsonl)"
    rows = {r["case_id"]: r for r in (json.loads(l) for l in versions[-1].read_text(encoding="utf-8").splitlines() if l.strip())}
    plan = next((r for r in rows.values() if r["ticket_id"] == "TKT-44005"), None)
    sso = next((r for r in rows.values() if r["ticket_id"] == "TKT-44021"), None)
    if plan is None or sso is None:
        return "dev/v2 has lost a case"
    if plan["expected_decision"] != "escalate" or plan["permitted_actions"] != ["route_to_person"]:
        return "TKT-44005 in dev/v2 does not take the reviewer's decision (a person decides what a plan includes)"
    if sso["expected_evidence"] != ["ev-documents-1"]:
        return "TKT-44021 in dev/v2 took the reviewer's evidence label, which names an article that does not apply"
    data = e.compared("dev")
    if data is None:
        return "the comparison on dev/v2 did not run"
    if data["worse"] or by_ticket(data).get("TKT-44005") != ("fail", "pass"):
        return "with the reviewer's label for TKT-44005 the candidate should no longer be worse anywhere"
    return None


def part_holdout(e: Env) -> str | None:
    if not (e.root / "evals" / "test").is_dir():
        return "there is no held-out set here (make m12-holdout)"
    data = e.compared("test")
    if data is None:
        return "the held-out comparison did not run (uv run python -m app.evals compare test)"
    c = data["candidate"]["all"]
    return None if c["n"] and c["pass"] == c["n"] else f"the candidate passes {c['pass']} of {c['n']} held-out cases"


GROUPS = {
    "core": [("tests", part_tests), ("devset", part_devset), ("compare", part_compare), ("report", part_report), ("regression", part_regression)],
    "review": [("review", part_review)],
    "holdout": [("holdout", part_holdout)],
}
START_HINT = {"ticketing": "make m12-mocks", "model": "make m12-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m12-evals: usage: check_m12.py [core|review|holdout] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m12-evals: use core, review or holdout")
        return 2
    final = FINAL[which]
    down = [s for s in ("postgres", "ticketing", "model") if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    if not (root / "app" / "evals").is_dir():
        print(f"SKIP {final}: there is no app/evals in {root}")
        return 2
    e = Env(root)
    failed = []
    try:
        if not e.prepare():
            print(f"SKIP {final}: the tables could not be created or the tickets could not be synced")
            return 2
        for name, fn in GROUPS[which]:
            problem = fn(e)
            if problem:
                failed.append(name)
                print(f"FAIL {name}: {problem}")
            else:
                print(f"PASS {name}")
    finally:
        services.send_fault("ticketing", "off")
        services.send_fault("model", "off")
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
