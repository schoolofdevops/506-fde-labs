"""Check the module 19 work.

Usage: uv run python scripts/check_m19.py [core|staged|beforeafter] [--root DIR]   (default: core)

core          tests     the module's tests pass (how a rate is written down, the funnel and the comparison, the practice weeks)
              load      the observation loads on the real page and the practice weeks load (21 sessions, 560 cases)
              funnel    the funnel counts what the application recorded (21 opened, 9 eligible, 5 opened, 3 accepted, 2 kept, 2 rejected,
                        21 completed; the release log, the spans and the stored sessions agree on 12 runs with no draft) and every rate
                        shows its two counts, with no percentage under 10 cases and a percentage from 10
              compare   the comparison counts what the practice file holds (the check counts it again from the file) and its tables follow
                        the same rule
              report    deliverables/support/adoption-report.md passes its check, quotes at least three counts the commands print and no count
                        they do not, names people and weeks in the staged comparison, has a review date, and copies with blame wording or a
                        claim that the assist is the reason for a change fail
staged        (optional) deliverables/support/staged-comparison.md passes the same kind of check
beforeafter   (optional) the before-and-after view counts the practice file and finds the change in the mix of case types

The core check needs the lab database (5460), the sandbox ticketing API (8610) and the model endpoint (8613). It starts its own copy of the
page on port 8600 (so 8600 must be free) with its spans in a scratch file, EMPTIES the approvals, the audit records, the notes, the usage
events, the release runs, the stored sessions and the practice cases, and reloads the plans and articles (never the customer's data). It
puts your data back at the end, pass or fail, with the commands your own path ran (migrate, the sync, `metrics load`), so the sessions, the
release log and the practice weeks agree again and the release stage, the switches and the access list are as that load leaves them. Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m19-...,
FAIL m19-...: ... or SKIP m19-...: ...
--root DIR checks the app in DIR/app (and the documents in DIR/deliverables) instead of this folder.
"""
from __future__ import annotations

import argparse
import csv
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fieldkit import docs, services  # noqa: E402

TOKEN = "lab-sandbox-token-not-real"
APP_PORT = services.port_of("app")
FINAL = {"core": "m19-metrics", "staged": "m19-staged", "beforeafter": "m19-beforeafter"}
TESTS = ("app/tests/test_metrics_rates.py", "app/tests/test_metrics_report.py", "app/tests/test_metrics_data.py")
FUNNEL = {"opened": 21, "sessions": 21, "served": 21, "eligible": 9, "opened_draft": 5, "as_is": 1, "with_edits": 2, "rejected": 2, "kept": 2,
          "completed": 21, "no_draft_log": 12, "no_draft_spans": 12, "no_draft_sessions": 12}
MIN_CASES = 10
GROUP_WORDS = ("tomas", "meera", "joel", "new", "experienced")


# What the learner's own path writes before any check: make mN-migrate, the sync, then `metrics load` (module 19 block c02, c06, c07; module 20
# c02, c06, c07; module 21 c02, c06, c07). The check empties all of it to count from a clean state, so it puts it back the same way.
PREPARE_STEPS = (("-m", "app.connector", "migrate"), ("-m", "app.evidence", "migrate"), ("-m", "app.ai", "migrate"),
                 ("-m", "app.actions", "migrate"), ("-m", "app.authz", "migrate"), ("-m", "app.release", "migrate"),
                 ("-m", "app.adoption", "migrate"), ("-m", "app.metrics", "migrate"), ("-m", "app.connector", "sync", "--full"),
                 ("-m", "app.observe", "reset"))


def restore_commands() -> list[tuple[str, ...]]:
    """The commands that leave the data as the learner's path left it before the check, in order: the last one needs the page running."""
    return [*PREPARE_STEPS, ("-m", "app.metrics", "load")]


def restore_note(module: int) -> str:
    """The one line printed when the data could not be put back: the commands that do it by hand."""
    return (f"NOTE: the check could not put your data back as it was. To reload it: make m{module}-migrate, start the page (make m{module}-app) "
            "and run: uv run python -m app.connector sync --full, then uv run python -m app.metrics load")


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m19check-"))
        self.traces = self.tmp / "traces.jsonl"
        base = {k: os.environ[k] for k in ("HOME", "PATH", "TERM", "LANG") if k in os.environ}
        self.env = {**base, "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1", "TICKETING_API_TOKEN": TOKEN,
                    "TICKETING_BASE_URL": f"http://127.0.0.1:{services.port_of('ticketing')}",
                    "APP_LOG_FILE": str(self.tmp / "app.log"), "TRACE_FILE": str(self.traces), "PROBE_PORT": str(APP_PORT),
                    "APP_DB_DSN": f"postgresql://lab:lab@127.0.0.1:{services.port_of('postgres')}/fde",
                    "MODEL_BASE_URL": f"http://127.0.0.1:{services.port_of('model')}/v1", "MODEL_API_KEY": "lab-model-key-not-real",
                    "MODEL_NAME": "recorded", "GENERATION_ENABLED": "on", "EXTERNAL_MODEL_CALLS": "on", "RELEASE_CONTROL": "on"}
        self.server: subprocess.Popen | None = None

    def run(self, *args: str, timeout: int = 180, **extra) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=self.root, env={**self.env, **extra}, capture_output=True, text=True, timeout=timeout)

    def metrics(self, *args: str, timeout: int = 300) -> subprocess.CompletedProcess:
        return self.run("-m", "app.metrics", *args, timeout=timeout)

    def prepare(self) -> bool:
        """Tables, plans and articles loaded, everything the module writes empty, all tickets synced, no spans yet."""
        services.send_fault("ticketing", "off")
        services.send_fault("model", "off")
        self.sandbox("POST", "/_lab/reset")
        return all(any(self.run(*s).returncode == 0 for _ in range(3)) for s in PREPARE_STEPS)

    def restore(self) -> bool:
        """Put the learner's data back as the lab's own commands leave it: the commands of restore_commands(), in that order, with the
        page writing its spans to the learner's own trace file. Runs in the `finally` of every check, whether it passed or not."""
        self.stop_app()
        self.env.pop("TRACE_FILE", None)   # the learner's var/traces.jsonl, not this check's scratch file
        if not all(any(self.run(*s).returncode == 0 for _ in range(3)) for s in restore_commands()[:-1]):
            return False
        if not self.start_app():
            return False
        try:
            p = self.metrics("load")
            return p.returncode == 0 and "21 sessions, 3 analysts" in p.stdout and "560 cases in weeks 1 to 8" in p.stdout
        finally:
            self.stop_app()

    def start_app(self) -> bool:
        log = (self.tmp / "server.log").open("ab")
        self.server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(APP_PORT), "--log-level", "warning"],
                                       cwd=self.root, env=self.env, stdout=log, stderr=log)
        for _ in range(80):
            if self.server.poll() is not None:
                return False
            if self.call("GET", "/health")[0] == 200:
                return True
            time.sleep(0.25)
        return False

    def stop_app(self) -> None:
        if self.server is not None:
            self.server.terminate()
            try:
                self.server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.server.kill()
            self.server = None

    def call(self, method: str, path: str) -> tuple[int, str]:
        try:
            c = http.client.HTTPConnection("127.0.0.1", APP_PORT, timeout=60)
            c.request(method, path)
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        except OSError:
            return 0, ""

    def sandbox(self, method: str, path: str):
        try:
            c = http.client.HTTPConnection("127.0.0.1", services.port_of("ticketing"), timeout=10)
            c.request(method, path, headers={"Authorization": f"Bearer {TOKEN}"})
            c.getresponse().read()
        except OSError:
            pass

    def json_of(self, *args: str) -> dict | None:
        p = self.metrics(*args, "--json")
        try:
            return json.loads(p.stdout) if p.returncode == 0 else None
        except ValueError:
            return None


def last(p: subprocess.CompletedProcess) -> str:
    return (p.stdout.strip().splitlines() or p.stderr.strip().splitlines() or ["no output"])[-1]


def section(text: str, label: str) -> str:
    """The text under the first heading that contains `label`, up to the next heading."""
    parts = [p.partition("\n") for p in re.split(r"^#{1,6}\s+", text, flags=re.M)[1:]]
    for title, _, body in parts:   # a heading that is exactly the label first: the document's own title can contain the same word
        if title.strip().lower() == label.lower():
            return body
    for title, _, body in parts:
        if label.lower() in title.lower():
            return body
    return ""


# --- counting the practice file again, without the app's code -----------------------------------------------

def practice_file(root: Path) -> list[dict]:
    with (root / "app" / "metrics" / "practice_cases.csv").open(newline="", encoding="utf-8") as f:
        return [{k: (v if k in ("case_id", "category", "level") else (int(v) if v != "" else None)) for k, v in r.items()} for r in csv.DictReader(f)]


def median(values: list[int]) -> float:
    v = sorted(values)
    mid = len(v) // 2
    return float(v[mid]) if len(v) % 2 else (v[mid - 1] + v[mid]) / 2


def expected_cells(rows: list[dict], by: str) -> dict[tuple[str, str], tuple]:
    """(group, arm) -> (cases, completed, reopened, median minutes or None) for eligible cases of weeks 5 and later."""
    pool = [r for r in rows if r["week"] >= 5 and r["eligible"]]
    key = {"all": lambda r: "all eligible cases", "level": lambda r: r["level"], "category": lambda r: r["category"],
           "category,level": lambda r: f"{r['category']} {r['level']}"}[by]
    out = {}
    for group in {key(r) for r in pool}:
        for arm in ("shown", "not shown"):
            mine = [r for r in pool if key(r) == group and bool(r["exposed"]) == (arm == "shown")]
            done = [r for r in mine if r["completed"]]
            minutes = [r["minutes"] for r in done]
            out[(group, arm)] = (len(mine), len(done), sum(r["reopened"] for r in done), None if len(minutes) < MIN_CASES else median(minutes))
    return out


def rate_problem(text: str) -> str | None:
    """Every `N of M (...)` in the output shows its counts, no percentage under 10 cases and a percentage from 10."""
    for n, d, tail in re.findall(r"(\d+) of (\d+) \(([^)]*)\)", text):
        n_, d_ = int(n), int(d)
        if d_ == 0 and "no cases" not in tail:
            return f"{n} of {d} should say 'no cases', it says '{tail}'"
        if 0 < d_ < MIN_CASES and "under 10 cases: no percentage" not in tail:
            return f"{n} of {d} is under {MIN_CASES} cases and should print no percentage, it prints '({tail})'"
        if d_ >= MIN_CASES and not re.fullmatch(r"\d+\.\d%", tail):
            return f"{n} of {d} should print a percentage with one decimal, it prints '({tail})'"
    return None


def valid_pairs(funnel: dict, compares: list[dict]) -> set[tuple[int, int]]:
    f = funnel
    acc = f["as_is"] + f["with_edits"]
    pairs = {(f["served"], f["opened"]), (f["eligible"], f["opened"]), (f["opened_draft"], f["eligible"]), (acc, f["eligible"]),
             (f["as_is"], acc), (f["with_edits"], acc), (f["kept"], f["eligible"]), (f["rejected"], f["eligible"]), (acc, f["opened"]),
             (f["completed"], f["opened"])}
    for c in compares:
        for g in c["groups"]:
            pairs |= {(g["completed"], g["cases"]), (g["reopened"], g["completed"])}
        if "shown" in c:
            s = c["shown"]
            pairs |= {(s["used"], s["shown"]), (s["accepted"], s["shown"]), (s["as_is"], s["accepted"]), (s["edited"], s["accepted"]), (s["rejected"], s["shown"])}
            pairs |= {tuple(c["level_mix"]["shown"]), tuple(c["level_mix"]["not_shown"])}
    return pairs


def doc_problem(e: Env, kind: str, sections_with_counts: tuple[str, ...], date_in: str, group_in: str, bad: str) -> str | None:
    f = e.root / "deliverables" / "support" / f"{kind}.md"
    if not f.is_file():
        return f"deliverables/support/{kind}.md is not there (uv run fde doc new {kind} support)"
    text = f.read_text(encoding="utf-8")
    spec = docs.load_spec("support", kind)
    res = docs.check_text(spec, text)
    if not res.ok:
        return "; ".join(res.problems)
    if sections_with_counts:
        funnel = e.json_of("funnel")
        compares = [e.json_of("compare", "--by", by) for by in ("all", "level", "category")]
        if funnel is None or any(c is None for c in compares):
            return "`metrics funnel --json` or `metrics compare --json` did not print"
        valid = valid_pairs(funnel, compares)
        body = "\n".join(section(text, s) for s in sections_with_counts)
        found = [(int(a), int(b)) for a, b in re.findall(r"(\d+)\s+of\s+(\d+)", body)]
        wrong = [p for p in found if p not in valid]
        if wrong:
            return f"'{wrong[0][0]} of {wrong[0][1]}' is not a count the commands print: write the counts the way the funnel and the comparison write them"
        if len(set(found)) < 3:
            return f"the sections {', '.join(repr(s) for s in sections_with_counts)} should quote at least three different counts, such as 3 of 9 (found {len(set(found))})"
    if not re.search(r"\b\d{4}-\d{2}-\d{2}\b", section(text, date_in)):
        return f"the section '{date_in}' needs a date written as YYYY-MM-DD"
    body = section(text, group_in).lower()
    named = [w for w in GROUP_WORDS if re.search(rf"\b{w}\b", body)]
    if not re.search(r"\bweeks?\b", body) or len(named) < 2:
        return f"the section '{group_in}' should say who is shown the assist in which week, naming at least two of {', '.join(GROUP_WORDS)} (found {', '.join(named) or 'none'})"
    if docs.check_text(spec, text + "\n\nThe analysts refuse to use it, and it is their fault.\n").ok:
        return "a document with blame wording should fail its check"
    if docs.check_text(spec, text + f"\n\n{bad}\n").ok:
        return "a document that says the assist is the reason for a change should fail its check"
    return None


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=600)
    return None if p.returncode == 0 else f"the tests fail ({last(p)})"


def part_load(e: Env) -> str | None:
    p = e.metrics("load")
    if p.returncode != 0 or "21 sessions, 3 analysts" not in p.stdout or "560 cases in weeks 1 to 8" not in p.stdout:
        return f"`metrics load` should load 21 sessions and 560 practice cases ({last(p)})"
    return None


def part_funnel(e: Env) -> str | None:
    doc = e.json_of("funnel")
    if doc is None:
        return "`metrics funnel --json` did not print the funnel"
    wrong = {k: (doc.get(k), v) for k, v in FUNNEL.items() if doc.get(k) != v}
    if wrong:
        return "the funnel counts differ from what was loaded (found, expected): " + ", ".join(f"{k} {a} {b}" for k, (a, b) in wrong.items())
    if not isinstance(doc.get("units"), int) or doc["units"] <= 0:
        return f"the shown runs should have recorded spend units ({doc.get('units')})"
    p = e.metrics("funnel")
    if p.returncode != 0 or "they agree" not in p.stdout:
        return f"`metrics funnel` should run and say the release log, the spans and the sessions agree ({last(p)})"
    problem = rate_problem(p.stdout)
    return f"`metrics funnel` prints a rate wrongly: {problem}" if problem else None


def part_compare(e: Env) -> str | None:
    rows = practice_file(e.root)
    for by in ("all", "level", "category", "category,level"):
        doc = e.json_of("compare", "--by", by)
        if doc is None:
            return f"`metrics compare --by {by} --json` did not print"
        want = expected_cells(rows, by)
        got = {(g["group"], g["arm"]): (g["cases"], g["completed"], g["reopened"], g["median_minutes"]) for g in doc["groups"]}
        if got != want:
            bad = next(k for k in sorted(set(got) | set(want)) if got.get(k) != want.get(k))
            return f"`compare --by {by}` for {bad[0]}, {bad[1]}: found {got.get(bad)}, the file holds {want.get(bad)}"
        p = e.metrics("compare", "--by", by)
        problem = rate_problem(p.stdout) if p.returncode == 0 else f"it did not run ({last(p)})"
        if problem:
            return f"`metrics compare --by {by}` prints a rate wrongly: {problem}"
        if "does not show" not in p.stdout:
            return f"`metrics compare --by {by}` should say what the comparison does not show"
    return None


def part_report(e: Env) -> str | None:
    return doc_problem(e, "adoption-report", ("Adoption", "Outcome"), "Review date", "Recommended staged comparison",
                       "The reopen rate fell because of the assist.")


# --- optional ---------------------------------------------------------------------------------------------

def part_staged(e: Env) -> str | None:
    f = e.root / "deliverables" / "support" / "staged-comparison.md"
    if not f.is_file():
        return "deliverables/support/staged-comparison.md is not there (uv run fde doc new staged-comparison support)"
    text = f.read_text(encoding="utf-8")
    if len(re.findall(r"\bout of\b", section(text, "Measures and denominators"))) < 2:
        return "the section 'Measures and denominators' should name each measure with the count it is taken out of, written with 'out of', at least twice"
    return doc_problem(e, "staged-comparison", (), "Review date", "Groups and weeks", "The reopen rate fell because of the assist.")


def part_beforeafter(e: Env) -> str | None:
    rows = practice_file(e.root)
    pooled = e.json_of("beforeafter")
    if pooled is None:
        return "`metrics beforeafter --json` did not print"
    for period, lo, hi in (("before", 1, 4), ("after", 5, 8)):
        mine = [r for r in rows if lo <= r["week"] <= hi]
        done = [r for r in mine if r["completed"]]
        want = (len(mine), len(done), sum(r["reopened"] for r in done), median([r["minutes"] for r in done]))
        got = next(c for c in pooled["rows"] if c["period"] == period)
        if (got["cases"], got["completed"], got["reopened"], got["median_minutes"]) != want:
            return f"`beforeafter` for {period}: found {(got['cases'], got['completed'], got['reopened'], got['median_minutes'])}, the file holds {want}"
    p = e.metrics("beforeafter", "--by", "category")
    if p.returncode != 0 or "The mix of cases changed most for how_to" not in p.stdout:
        return f"`metrics beforeafter --by category` should find that the mix changed most for how_to ({last(p)})"
    problem = rate_problem(p.stdout)
    return f"`metrics beforeafter --by category` prints a rate wrongly: {problem}" if problem else None


GROUPS = {
    "core": [("tests", part_tests), ("load", part_load), ("funnel", part_funnel), ("compare", part_compare), ("report", part_report)],
    "staged": [("load", part_load), ("staged", part_staged)],
    "beforeafter": [("load", part_load), ("beforeafter", part_beforeafter)],
}
NEEDS = ("postgres", "ticketing", "model")
START_HINT = {"ticketing": "make m19-mocks", "model": "make m19-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m19-metrics: usage: check_m19.py [core|staged|beforeafter] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m19-metrics: use core, staged or beforeafter")
        return 2
    final = FINAL[which]
    down = [s for s in NEEDS if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    if services.reachable("app"):
        print(f"SKIP {final}: port {APP_PORT} is in use. Stop the page first (Ctrl+C in its terminal): the check starts its own copy")
        return 2
    if not (root / "app" / "metrics").is_dir():
        print(f"SKIP {final}: there is no app/metrics in {root}")
        return 2
    e = Env(root)
    failed = []
    try:
        if not e.prepare():
            print(f"SKIP {final}: the tables could not be created or the tickets could not be synced")
            return 2
        todo = list(GROUPS[which])
        if todo and todo[0][0] == "tests":
            # Run the tests first, then empty everything again, so the counts the later parts compare are those of the loaded
            # observation only (the order the learner leaves things in: tests, then the app started, then the counts).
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
            print(f"SKIP {final}: the page did not start on port {APP_PORT}")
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
            print(restore_note(19))
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
