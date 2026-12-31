"""Check the module 18 work.

Usage: uv run python scripts/check_m18.py [core|escalation|drill] [--root DIR]   (default: core)

core        tests     the module's tests pass (the rule, the block order, the report, the page with the placement setting)
            load      the recorded observation loads on the real page and the page and the observer agree on every ticket
            patterns  the report sorts the 21 sessions into 2 used, 3 low trust, 4 poor placement and 12 not eligible, and the application's
                      own counts match what was loaded (9 drafts offered; 1 used as is, 2 with edits, 2 not used)
            replay    with the assist above the note box it is in view before the first keystroke in 9 of 9 sessions instead of 5 of 9,
                      4 of 4 placement sessions gain it and the low trust sessions are unchanged
            change    the live page puts the assist after the note box by default and before it with ASSIST_PLACEMENT=before_note
            rollout   stage opt_in, two analysts in the opt-in group: they are shown the assist on the real page, the third is not
            plan      deliverables/support/rollout-plan.md passes its check, quotes counts from the report, names who is in the opt-in
                      group, has a review date, and a copy with blame wording fails
escalation  (optional) the reply in deliverables/support/escalation-reply.md passes the same kind of check
drill       (optional) the three incident documents in deliverables/support pass their checks and the review names a test that exists

The core and the escalation check need the lab database (5460), the sandbox ticketing API (8610) and the model endpoint (8613). The check
starts its own copy of the page on port 8600 (so 8600 must be free) with its spans in a scratch file, EMPTIES the approvals, the audit
records, the notes, the usage events, the release runs and the stored sessions, and reloads the plans and articles (never the customer's
data). It puts generation on and the release stage back at the end. Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m18-...,
FAIL m18-...: ... or SKIP m18-...: ...
--root DIR checks the app in DIR/app (and the documents in DIR/deliverables) instead of this folder.
"""
from __future__ import annotations

import argparse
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
FINAL = {"core": "m18-adoption", "escalation": "m18-escalation", "drill": "m18-drill"}
TESTS = ("app/tests/test_adoption_rules.py", "app/tests/test_adoption_layout.py", "app/tests/test_adoption_report.py", "app/tests/test_adoption_page.py")
PATTERNS = {"used": 2, "trust": 3, "placement": 4, "not_eligible": 12}
ANALYSTS = ("tomas", "meera", "joel")
DRILL_KINDS = ("incident-initial", "incident-recovery", "pir")


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m18check-"))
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

    def adoption(self, *args: str, timeout: int = 300) -> subprocess.CompletedProcess:
        return self.run("-m", "app.adoption", *args, timeout=timeout)

    def release(self, *args: str, timeout: int = 180) -> subprocess.CompletedProcess:
        return self.run("-m", "app.release", *args, timeout=timeout)

    def prepare(self) -> bool:
        """Tables, plans and articles loaded, everything the module writes empty, all tickets synced, no spans yet."""
        services.send_fault("ticketing", "off")
        services.send_fault("model", "off")
        self.sandbox("POST", "/_lab/reset")
        steps = [("-m", "app.connector", "migrate"), ("-m", "app.evidence", "migrate"), ("-m", "app.ai", "migrate"),
                 ("-m", "app.actions", "migrate"), ("-m", "app.authz", "migrate"), ("-m", "app.release", "migrate"),
                 ("-m", "app.adoption", "migrate"), ("-m", "app.connector", "sync", "--full"), ("-m", "app.observe", "reset")]
        return all(any(self.run(*s).returncode == 0 for _ in range(3)) for s in steps)

    def start_app(self, placement: str | None = None) -> bool:
        if placement:
            self.env["ASSIST_PLACEMENT"] = placement
        else:
            self.env.pop("ASSIST_PLACEMENT", None)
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
        p = self.adoption(*args, "--json")
        try:
            return json.loads(p.stdout) if p.returncode == 0 else None
        except ValueError:
            return None

    def figures(self) -> set[int]:
        found: set[int] = set()
        for cmd in ("report", "replay"):
            found |= flatten(self.json_of(cmd))
        return found


def flatten(doc) -> set[int]:
    if isinstance(doc, bool):
        return set()
    if isinstance(doc, int):
        return {doc}
    if isinstance(doc, dict):
        return set().union(*(flatten(v) for v in doc.values())) if doc else set()
    if isinstance(doc, (list, tuple)):
        return set().union(*(flatten(v) for v in doc)) if doc else set()
    return set()


def last(p: subprocess.CompletedProcess) -> str:
    return (p.stdout.strip().splitlines() or p.stderr.strip().splitlines() or ["no output"])[-1]


def of(cell) -> str:
    """A replay cell [in view, sessions] as `5 of 9`, or `nothing counted` when the command printed none."""
    return f"{cell[0]} of {cell[1]}" if cell else "nothing counted"


def named(counts: dict) -> str:
    """Counts as a plain list: {'used': 2, 'not_eligible': 12} -> `2 used, 12 not eligible`."""
    return ", ".join(f"{n} {name.replace('_', ' ')}" for name, n in counts.items())


def section(text: str, label: str) -> str:
    """The text under the first heading that contains `label`, up to the next heading."""
    parts = re.split(r"^#{1,6}\s+", text, flags=re.M)
    for part in parts[1:]:
        title, _, body = part.partition("\n")
        if label.lower() in title.lower():
            return body
    return ""


def doc_problem(e: Env, kind: str, counts_in: str, date_in: str, scope_in: str | None = None) -> str | None:
    """Structure only: sections (the kit's checker), two counts quoted from the report, a date, who is named, and no blame wording."""
    f = e.root / "deliverables" / "support" / f"{kind}.md"
    if not f.is_file():
        return f"deliverables/support/{kind}.md is not there (uv run fde doc new {kind} support)"
    text = f.read_text(encoding="utf-8")
    spec = docs.load_spec("support", kind)
    res = docs.check_text(spec, text)
    if not res.ok:
        return "; ".join(res.problems)
    figs = e.figures()
    good = [(a, b) for a, b in re.findall(r"(\d+)\s+of\s+(\d+)", section(text, counts_in)) if int(a) in figs and int(b) in figs]
    if len(good) < 2:
        return f"the section '{counts_in}' should quote at least two counts that are in the report, written the way it writes them, such as 4 of 9 (found {len(good)})"
    if not re.search(r"\b\d{4}-\d{2}-\d{2}\b", section(text, date_in)):
        return f"the section '{date_in}' needs a date written as YYYY-MM-DD"
    if scope_in:
        p = e.release("cohort", "list")
        group = [n for n in ANALYSTS if n in p.stdout]
        if not group:
            return "the opt-in group is empty, so there is no narrower scope to write down"
        missing = [n for n in group if n not in section(text, scope_in).lower()]
        if missing:
            return f"the section '{scope_in}' should name everyone in the opt-in group; missing {', '.join(missing)}"
    if docs.check_text(spec, text + "\n\nThe analysts refuse to use it, and it is their fault.\n").ok:
        return "a document with blame wording should fail its check"
    return None


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=600)
    return None if p.returncode == 0 else f"the tests fail ({last(p)})"


def part_load(e: Env) -> str | None:
    p = e.adoption("load")
    if p.returncode != 0 or "page and observer agree on every ticket: yes" not in p.stdout or "stored 21 sessions" not in p.stdout:
        return f"`adoption load` should open 21 pages and agree with the observer on every ticket ({last(p)})"
    return None


def part_patterns(e: Env) -> str | None:
    doc = e.json_of("report")
    if doc is None:
        return "`adoption report --json` did not print the report"
    if doc["sessions"] != 21 or doc["eligible"] != 9:
        return f"the report should count 21 sessions and 9 where a draft was offered ({doc['sessions']}, {doc['eligible']})"
    u = doc["usage"]
    if (u["offered"], u["used_as_is"], u["used_with_edits"], u["not_used"]) != (9, 1, 2, 2) or doc["no_draft"] != 12:
        return (f"the application's own counts do not match what was loaded: it counts {u['offered']} drafts offered (should be 9), "
                f"{u['used_as_is']} used as is (1), {u['used_with_edits']} used with edits (2), {u['not_used']} not used (2) "
                f"and {doc['no_draft']} sessions with no draft (12)")
    if doc["patterns"] != PATTERNS:
        return f"the sessions should sort into {named(PATTERNS)}; your rule gave {named(doc['patterns'])}"
    return None


def part_replay(e: Env) -> str | None:
    r = e.json_of("replay")
    if r is None:
        return "`adoption replay --json` did not print the replay"
    rec, rep = r["recorded"], r["replay"]
    if rec.get("all") != [5, 9] or rep.get("all") != [9, 9]:
        return f"the assist should be in view before typing in 5 of 9 sessions as recorded and 9 of 9 in the replay; it found {of(rec.get('all'))} as recorded and {of(rep.get('all'))} in the replay"
    if rec.get("placement") != [0, 4] or rep.get("placement") != [4, 4]:
        return f"the poor placement sessions should go from 0 of 4 to 4 of 4; they went from {of(rec.get('placement'))} to {of(rep.get('placement'))}"
    if rec.get("trust") != [3, 3] or rep.get("trust") != [3, 3]:
        return f"the low trust sessions should be unchanged at 3 of 3; they went from {of(rec.get('trust'))} to {of(rep.get('trust'))}"
    return None


def part_change(e: Env) -> str | None:
    p = e.adoption("layout")
    if p.returncode != 0 or "block 4 of 4, after the note box" not in p.stdout:
        return f"by default the assist should be the last block, after the note box ({last(p)})"
    e.stop_app()
    if not e.start_app("before_note"):
        return "the page did not start again with ASSIST_PLACEMENT=before_note"
    p = e.adoption("layout")
    if p.returncode != 0 or "block 3 of 4, before the note box" not in p.stdout:
        return f"with ASSIST_PLACEMENT=before_note the assist should be block 3 of 4, before the note box ({last(p)})"
    return None


def part_rollout(e: Env) -> str | None:
    for args in (("stage", "opt_in"), ("cohort", "add", "meera"), ("cohort", "add", "joel")):
        p = e.release(*args)
        if p.returncode != 0:
            return f"`release {' '.join(args)}` failed ({last(p)})"
    p = e.adoption("who")
    rows = dict(re.findall(r"^(tomas|meera|joel)\s+(yes|no)\s*$", p.stdout, re.M))
    if p.returncode != 0 or rows != {"tomas": "no", "meera": "yes", "joel": "yes"}:
        return f"`adoption who` should say meera and joel are shown the assist and tomas is not ({', '.join(f'{k} {v}' for k, v in rows.items()) or last(p)})"
    if "set_stage" not in p.stdout or "add_cohort" not in p.stdout:
        return "`adoption who` should list the audit records of the stage change and the opt-in group"
    shown = e.release("peek", "TKT-48213", "--as", "meera").stdout
    hidden = e.release("peek", "TKT-48213", "--as", "tomas").stdout
    if ", assist shown" not in shown or "assist not shown" not in hidden:
        return f"on the real page meera should be shown the assist and tomas not ({shown.strip()} / {hidden.strip()})"
    return None


def part_plan(e: Env) -> str | None:
    return doc_problem(e, "rollout-plan", "Evidence", "Review date", "Narrower scope")


# --- optional ---------------------------------------------------------------------------------------------

def part_escalation(e: Env) -> str | None:
    return doc_problem(e, "escalation-reply", "Where things stand", "Next update date")


def part_drill(e: Env) -> str | None:
    base = e.root / "deliverables" / "support"
    texts = {}
    for kind in DRILL_KINDS:
        f = base / f"{kind}.md"
        if not f.is_file():
            return f"deliverables/support/{kind}.md is not there (uv run fde doc new {kind} support)"
        texts[kind] = f.read_text(encoding="utf-8")
        res = docs.check_text(docs.load_spec("support", kind), texts[kind])
        if not res.ok:
            return f"{kind}: " + "; ".join(res.problems)
    named = re.findall(r"(app/tests/test_\w+\.py)(?:::(test_\w+))?", texts["pir"].split("Regression test", 1)[-1])
    if not named:
        return "the review should name a regression test as app/tests/<file>.py::<test name>"
    path, func = named[0]
    f = e.root / path
    if not f.is_file() or (func and f"def {func}(" not in f.read_text()):
        return f"the regression test {path}{'::' + func if func else ''} does not exist in the app"
    if not (e.root / "app" / "incident").is_dir():
        return "app/incident is missing: the drill plays the incident of module 17"
    return None


GROUPS = {
    "core": [("tests", part_tests), ("load", part_load), ("patterns", part_patterns), ("replay", part_replay), ("change", part_change),
             ("rollout", part_rollout), ("plan", part_plan)],
    "escalation": [("load", part_load), ("escalation", part_escalation)],
    "drill": [("drill", part_drill)],
}
NEEDS = ("postgres", "ticketing", "model")
START_HINT = {"ticketing": "make m18-mocks", "model": "make m18-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m18-adoption: usage: check_m18.py [core|escalation|drill] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m18-adoption: use core, escalation or drill")
        return 2
    final = FINAL[which]
    if which == "drill":  # the documents need no running service
        problem = part_drill(Env(root))
        print(f"FAIL drill: {problem}" if problem else "PASS drill")
        print(f"FAIL {final}: not yet right: drill" if problem else f"PASS {final}")
        return 1 if problem else 0
    down = [s for s in NEEDS if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    if services.reachable("app"):
        print(f"SKIP {final}: port {APP_PORT} is in use. Stop the page first (Ctrl+C in its terminal): the check starts its own copy")
        return 2
    if not (root / "app" / "adoption").is_dir():
        print(f"SKIP {final}: there is no app/adoption in {root}")
        return 2
    e = Env(root)
    failed = []
    try:
        if not e.prepare():
            print(f"SKIP {final}: the tables could not be created or the tickets could not be synced")
            return 2
        todo = list(GROUPS[which])
        if todo and todo[0][0] == "tests":
            # The page tests open real ticket pages, and each one writes a usage event to the lab database. Run them before the
            # page is started, then empty everything again, so the counts `patterns` compares are those of the loaded observation only.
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
        e.run("-m", "app.ai", "migrate")       # generation back on
        e.run("-m", "app.release", "migrate")  # stage and opt-in group back to the start
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
