"""Check the module 9 work.

Usage: uv run python scripts/check_m9.py [core|assistant|demo|embed] [--root DIR]   (default: core)

core       the ticket page shows the evidence of three systems with source links, says what to do by hand when a source
           has nothing or the database is out, saves an editable note with the caller's name, applies the entitlement
           rule correctly, records usage events, and its tests pass.
assistant  (optional) expiring_soon handles the day a plan ends, and its tests are in place
demo       (optional) a ticket with no matching article says so and offers a manual search; your demo notes are filled in
embed      (optional) m9/embed-decision.md names one of the three options and gives a reason

Needs the sandbox ticketing API (port 8610) and the lab database (port 5460) running, and port 8600 free: the check
starts its own copy of the page there. It EMPTIES the notes and usage events and reloads the plans and articles (never
the customer's data). Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m9-..., FAIL m9-...: ... or SKIP m9-...: ...
--root DIR checks the app in DIR/app and the files in DIR/m9 instead of this folder.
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

from fieldkit import services  # noqa: E402

TOKEN = "lab-sandbox-token-not-real"
APP_PORT = services.port_of("app")
FINAL = {"core": "m9-slice", "assistant": "m9-assistant", "demo": "m9-demo", "embed": "m9-embed"}
OPTIONS = ("embed", "deep-link", "change scope")


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m9check-"))
        base = {k: os.environ[k] for k in ("HOME", "PATH", "TERM", "LANG") if k in os.environ}
        self.env = {**base, "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1", "TICKETING_API_TOKEN": TOKEN,
                    "TICKETING_BASE_URL": f"http://127.0.0.1:{services.port_of('ticketing')}",
                    "APP_LOG_FILE": str(self.tmp / "app.log"),
                    "APP_DB_DSN": f"postgresql://lab:lab@127.0.0.1:{services.port_of('postgres')}/fde"}
        self.server: subprocess.Popen | None = None

    def run(self, *args: str, timeout: int = 120, **extra) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=self.root, env={**self.env, **extra}, capture_output=True, text=True, timeout=timeout)

    def prepare(self) -> bool:
        """Tables, plans and articles loaded, notes and usage events empty, all 60 tickets synced."""
        services.send_fault("ticketing", "off")
        steps = [("-m", "app.connector", "migrate"), ("-m", "app.evidence", "migrate"), ("-m", "app.connector", "sync", "--full")]
        return all(self.run(*s).returncode == 0 for s in steps)

    def start_app(self, **extra) -> bool:
        log = (self.tmp / "server.log").open("ab")
        self.server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(APP_PORT), "--log-level", "warning"],
                                       cwd=self.root, env={**self.env, **extra}, stdout=log, stderr=log)
        for _ in range(80):
            if self.server.poll() is not None:
                return False
            if self.get("/health")[0] == 200:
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

    def get(self, path: str, headers: dict | None = None) -> tuple[int, str]:
        return self._call("GET", path, None, headers)

    def post(self, path: str, fields: dict, headers: dict | None = None) -> tuple[int, str]:
        from urllib.parse import urlencode
        h = {"Content-Type": "application/x-www-form-urlencoded", **(headers or {})}
        return self._call("POST", path, urlencode(fields), h)

    def _call(self, method, path, body, headers) -> tuple[int, str]:
        try:
            c = http.client.HTTPConnection("127.0.0.1", APP_PORT, timeout=10)
            c.request(method, path, body=body, headers=headers or {})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        except OSError:
            return 0, ""

    def sql(self, query: str):
        p = self.run("-c", "import psycopg, os, json; c = psycopg.connect(os.environ['APP_DB_DSN'], options='-c search_path=app'); "
                           f"print(json.dumps(c.execute({query!r}).fetchall(), default=str))")
        return json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else None


def need(text: str, *wanted: str) -> str | None:
    missing = [w for w in wanted if w not in text]
    return None if not missing else "the page lacks " + "; ".join(repr(m) for m in missing)


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    if not (e.root / "app" / "tests" / "test_entitlement_rule.py").is_file():
        return "app/tests/test_entitlement_rule.py does not exist yet: write your test for the entitlement rule"
    p = e.run("-m", "pytest", "app/tests/test_evidence.py", "app/tests/test_entitlement_rule.py", "-q", "-p", "no:cacheprovider", timeout=180)
    tail = (p.stdout.strip().splitlines() or ["no output"])[-1]
    return None if p.returncode == 0 else f"the tests fail ({tail})"


def part_panel(e: Env) -> str | None:
    status, text = e.get("/tickets/TKT-48213")
    if status != 200:
        return f"the page answered {status}"
    return need(text, "<h2>History</h2>", "<h2>Evidence</h2>", "ev-ticketing-1", "ev-entitlements-1", "ev-documents-1",
                "https://ticketing.example.test/tickets/TKT-48213", "https://accounts.example.test/customers/CUS-1042/plan",
                "https://help.example.test/articles/DOC-101?version=2", "Exports: no limit.")


def part_fallback(e: Env) -> str | None:
    status, text = e.get("/tickets/TKT-44000")
    if status != 200 or "No entitlement record for CUS-1925" not in text:
        return "a customer with no plan record is not named as a gap on the page"
    e.stop_app()
    if not e.start_app(APP_DB_DSN="postgresql://lab:lab@127.0.0.1:1/fde"):
        return "the page did not start with the database unreachable"
    status, text = e.get("/tickets/TKT-48213")
    e.stop_app()
    if not e.start_app():
        return "the page did not start again"
    if status != 200:
        return f"with the database out the page answered {status}, not 200"
    return need(text, "<h2>History</h2>", "Evidence is not available")


def part_note(e: Env) -> str | None:
    s, _ = e.post("/tickets/TKT-48213/note", {"body": "Enterprise plan, no export limit. <b>checked</b>"})
    if s not in (200, 303):
        return f"saving a note answered {s}"
    _, text = e.get("/tickets/TKT-48213")
    if "Enterprise plan, no export limit. &lt;b&gt;checked&lt;/b&gt;" not in text:
        return "the saved note is not shown again (or its markup is not escaped)"
    if "Last saved by tomas" not in text:
        return "the note does not say who saved it"
    e.post("/tickets/TKT-48213/note", {"body": "Second version."}, {"X-Lab-User": "anjali"})
    _, text = e.get("/tickets/TKT-48213")
    return None if "Second version." in text and "Last saved by anjali" in text else "saving again does not replace the note and the author"


def part_rule(e: Env) -> str | None:
    code = ("import json; from datetime import date; from app.evidence.rules import export_allowance as f\n"
            "p = lambda l, to=date(2026, 12, 31): {'export_limit_per_day': l, 'valid_from': date(2026, 1, 1), 'valid_to': to}\n"
            "d = date(2026, 10, 5)\n"
            "c = {'none': f(p(0), d), 'unlimited': f(p(None), d), 'ten': f(p(10), d), 'last_day': f(p(10, d), d),\n"
            "     'day_after': f(p(10, d), date(2026, 10, 6)), 'before': f(p(10), date(2025, 12, 31))}\n"
            "print(json.dumps({k: [v.allowed, v.limit, v.reason] for k, v in c.items()}))")
    p = e.run("-c", code)
    if p.returncode != 0:
        return "app/evidence/rules.py could not be used: " + (p.stderr.strip().splitlines() or ["no error text"])[-1]
    got = json.loads(p.stdout)
    want = {"none": [False, 0, "plan_has_no_export"], "unlimited": [True, None, "unlimited"], "ten": [True, 10, "limited"],
            "last_day": [True, 10, "limited"], "day_after": [False, 0, "plan_not_in_force"], "before": [False, 0, "plan_not_in_force"]}
    wrong = [k for k in want if got.get(k) != want[k]]
    if wrong:
        return "the export rule is wrong for: " + ", ".join(wrong)
    _, text = e.get("/tickets/TKT-44005")
    return None if "Exports: not included in this plan." in text else "the page for a free plan does not say exports are not included"


def part_usage(e: Env) -> str | None:
    rows = e.sql("SELECT ticket_id, actor, event, category FROM usage_events WHERE ticket_id = 'TKT-48213' ORDER BY id")
    if rows is None:
        return "the usage events could not be read"
    events = {(r[1], r[2], r[3]) for r in rows}
    wanted = {("tomas", "exposed", "data_export"), ("tomas", "used", "data_export")}
    return None if wanted <= events else f"expected an exposed and a used event for tomas, found {sorted(events)}"


# --- optional ---------------------------------------------------------------------------------------------

def part_assistant(e: Env) -> str | None:
    code = ("import json; from datetime import date; from app.evidence.rules import expiring_soon as f\n"
            "t = date(2026, 11, 1); e = lambda n: {'valid_to': date.fromordinal(t.toordinal() + n)}\n"
            "print(json.dumps({'ten': f(e(10), t), 'today': f(e(0), t), 'yesterday': f(e(-1), t), 'd30': f(e(30), t), 'd31': f(e(31), t)}))")
    p = e.run("-c", code)
    if p.returncode != 0:
        return "expiring_soon is not in app/evidence/rules.py (apply the assistant's change first)"
    got = json.loads(p.stdout)
    if got != {"ten": True, "today": True, "yesterday": False, "d30": True, "d31": False}:
        wrong = [k for k, v in {"today": True, "yesterday": False, "d30": True, "d31": False}.items() if got[k] != v]
        return "expiring_soon is wrong for: " + ", ".join(wrong)
    files = sorted((e.root / "app" / "tests").glob("test_expiry*.py"))
    count = sum(len(re.findall(r"^def test_", f.read_text(), re.M)) for f in files)
    if count < 5:
        return f"expected the assistant's 2 tests and at least 3 of your own, found {count} tests in app/tests/test_expiry*.py"
    t = e.run("-m", "pytest", *[str(f) for f in files], "-q", "-p", "no:cacheprovider")
    if t.returncode != 0:
        return "the expiry tests fail: " + (t.stdout.strip().splitlines() or ["no output"])[-1]
    if not e.start_app():
        return "the page did not start"
    _, text = e.get("/tickets/TKT-44008")
    return None if "The plan ends on 2026-11-01." in text else "the page for a plan that ends today does not say so"


def fields(path: Path) -> dict[str, str]:
    out = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^([A-Za-z][A-Za-z ]+):\s*(.*)$", line)
            if m:
                out[m.group(1).strip().lower()] = m.group(2).strip()
    return out


def filled(value: str | None, words: int = 3) -> bool:
    return bool(value) and "todo" not in value.lower() and len(value.split()) >= words


def part_demo(e: Env) -> str | None:
    if not e.start_app():
        return "the page did not start"
    _, text = e.get("/tickets/TKT-44026")
    if "No article matches" not in text or "https://help.example.test/search" not in text:
        return "a ticket with no matching article does not say so and offer a manual search"
    _, other = e.get("/tickets/TKT-48213")
    if "No article matches" in other:
        return "a ticket that has articles also shows the empty-list message"
    f = fields(e.root / "m9" / "demo-notes.md")
    missing = [k for k in ("ticket", "observed", "fix shipped") if not filled(f.get(k), 2)]
    return None if not missing else "m9/demo-notes.md is not filled in: " + ", ".join(missing)


def part_embed(e: Env) -> str | None:
    f = fields(e.root / "m9" / "embed-decision.md")
    if f.get("decision", "").lower() not in OPTIONS:
        return "m9/embed-decision.md needs a line 'Decision:' with one of: " + ", ".join(OPTIONS)
    missing = [k for k in ("why", "what the analyst still does by hand") if not filled(f.get(k), 6)]
    return None if not missing else "m9/embed-decision.md is not filled in: " + ", ".join(missing)


GROUPS = {
    "core": [("tests", part_tests), ("panel", part_panel), ("fallback", part_fallback), ("note", part_note),
             ("rule", part_rule), ("usage", part_usage)],
    "assistant": [("assistant", part_assistant)],
    "demo": [("demo", part_demo)],
    "embed": [("embed", part_embed)],
}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m9-slice: usage: check_m9.py [core|assistant|demo|embed] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m9-slice: use core, assistant, demo or embed")
        return 2
    final = FINAL[which]
    needs = [] if which == "embed" else ["postgres", "ticketing"]
    down = [s for s in needs if not services.reachable(s)]
    if down:
        hint = {"ticketing": "make m9-ticketing", "postgres": "make db-up"}
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {hint[s]})" for s in down))
        return 2
    if which != "embed" and services.reachable("app"):
        print(f"SKIP {final}: port {APP_PORT} is in use. Stop your own copy of the page (Ctrl+C in its terminal); this check starts its own.")
        return 2
    if not (root / "app" / "evidence").is_dir():
        print(f"SKIP {final}: there is no app/evidence in {root}")
        return 2
    e = Env(root)
    failed = []
    try:
        if which != "embed" and not e.prepare():
            print(f"SKIP {final}: the tables could not be created or the tickets could not be synced")
            return 2
        if which in ("core",) and not e.start_app():
            print(f"SKIP {final}: the page did not start (see {e.tmp / 'server.log'})")
            return 2
        for name, fn in GROUPS[which]:
            problem = fn(e)
            if problem:
                failed.append(name)
                print(f"FAIL {name}: {problem}")
            else:
                print(f"PASS {name}")
    finally:
        e.stop_app()
        services.send_fault("ticketing", "off")
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
