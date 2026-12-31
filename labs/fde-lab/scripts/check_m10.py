"""Check the module 10 work.

Usage: uv run python scripts/check_m10.py [core|search|live] [--root DIR]   (default: core)

core    the ticket page classifies a ticket with a checked answer and offers a draft whose citations are on the page;
        a wrong category or an unknown citation goes to a person; when sources on one topic disagree the stronger
        authority governs, then the newer date; a ticket with no article or past resolution goes to a person with no
        model call; either switch off leaves the evidence panel; and the tests pass.
search  (optional) m10/compare_search.py scores both searches on the twenty tickets and m10/search-decision.md is filled in
live    (optional) m10/live-notes.md is filled in

core needs the sandbox ticketing API (port 8610), the model endpoint with recorded answers (port 8613) and the lab
database (port 5460) running, and port 8600 free: the check starts its own copy of the page there. It EMPTIES the
notes and usage events, reloads the plans and articles and puts both switches back to on (never the customer's data).
Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m10-..., FAIL m10-...: ... or SKIP m10-...: ...
--root DIR checks the app in DIR/app and the files in DIR/m10 instead of this folder.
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
FINAL = {"core": "m10-assist", "search": "m10-search", "live": "m10-live"}
TESTS = ("app/tests/test_ai_output.py", "app/tests/test_governing.py", "app/tests/test_assist.py")


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m10check-"))
        base = {k: os.environ[k] for k in ("HOME", "PATH", "TERM", "LANG") if k in os.environ}
        self.env = {**base, "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1", "TICKETING_API_TOKEN": TOKEN,
                    "TICKETING_BASE_URL": f"http://127.0.0.1:{services.port_of('ticketing')}",
                    "APP_LOG_FILE": str(self.tmp / "app.log"),
                    "APP_DB_DSN": f"postgresql://lab:lab@127.0.0.1:{services.port_of('postgres')}/fde",
                    "MODEL_BASE_URL": f"http://127.0.0.1:{services.port_of('model')}/v1", "MODEL_API_KEY": "lab-model-key-not-real",
                    "MODEL_NAME": "recorded", "GENERATION_ENABLED": "on", "EXTERNAL_MODEL_CALLS": "on"}
        self.server: subprocess.Popen | None = None

    def run(self, *args: str, timeout: int = 120, **extra) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=self.root, env={**self.env, **extra}, capture_output=True, text=True, timeout=timeout)

    def prepare(self) -> bool:
        """Tables, plans, articles and past resolutions loaded, notes and usage events empty, both switches on, all 60 tickets synced."""
        services.send_fault("ticketing", "off")
        services.send_fault("model", "off")
        steps = [("-m", "app.connector", "migrate"), ("-m", "app.evidence", "migrate"), ("-m", "app.ai", "migrate"),
                 ("-m", "app.connector", "sync", "--full")]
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



def assist_of(text: str) -> str:
    """The Assist section of a ticket page, or the empty string."""
    m = re.search(r'<section id="assist">.*?</section>', text, re.S)
    return m.group(0) if m else ""


def need(text: str, *wanted: str) -> str | None:
    missing = [w for w in wanted if w not in text]
    return None if not missing else "the page lacks " + "; ".join(repr(m) for m in missing)


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    if not (e.root / "app" / "tests" / "test_governing.py").is_file():
        return "app/tests/test_governing.py does not exist yet: write your tests for the rule that settles which source governs"
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=240)
    tail = (p.stdout.strip().splitlines() or ["no output"])[-1]
    return None if p.returncode == 0 else f"the tests fail ({tail})"


def part_draft(e: Env) -> str | None:
    status, text = e.get("/tickets/TKT-48213")
    if status != 200:
        return f"the page answered {status}"
    return need(assist_of(text), "Category: data_export (confidence 0.94)", "Draft reply", '<a href="#ev-documents-1">ev-documents-1</a>',
                '<a href="#ev-documents-2">ev-documents-2</a>', "Answer source: recording. Model calls: 2")


def part_structured(e: Env) -> str | None:
    a = assist_of(e.get("/tickets/TKT-44005")[1])
    if "Route to a person:" not in a or "export_scheduling" not in a:
        return "a category that is not in the list is not routed to a person (TKT-44005)"
    return "a draft is still offered after a classification that could not be used (TKT-44005)" if "Draft reply" in a else None


def part_citations(e: Env) -> str | None:
    a = assist_of(e.get("/tickets/TKT-48590")[1])
    if "refunded in full" in a:
        return "a draft that cites a source that is not on the page is still shown (TKT-48590)"
    return None if "Route to a person:" in a and "ev-documents-7" in a else "the rejected draft is not routed to a person with the reason (TKT-48590)"


def part_conflict(e: Env) -> str | None:
    a = assist_of(e.get("/tickets/TKT-44021")[1])
    if "temporary password for the user" in a:
        return "the draft still follows the past resolution against the policy (TKT-44021)"
    problem = need(a, "support never sets or sends a password [ev-documents-1]", "the stronger authority wins")
    if problem or a.count('class="set-aside"') != 3:
        return problem or "expected three sources set aside under the policy (TKT-44021)"
    b = assist_of(e.get("/tickets/TKT-44017")[1])
    return need(b, "same authority, newer effective date", '<a href="#ev-documents-3">ev-documents-3</a>')


def part_thin(e: Env) -> str | None:
    a = assist_of(e.get("/tickets/TKT-44026")[1])
    if "Draft reply" in a:
        return "a ticket with no article and no past resolution still gets a draft (TKT-44026)"
    return need(a, "Route to a person:", "Model calls: 0, cost units: 0")


def part_fallback(e: Env) -> str | None:
    if e.run("-m", "app.ai", "switch", "GENERATION_ENABLED", "off").returncode != 0:
        return "the switch could not be set"
    status, text = e.get("/tickets/TKT-48213")
    e.run("-m", "app.ai", "switch", "GENERATION_ENABLED", "on")
    if status != 200 or "Assist is switched off (GENERATION_ENABLED is off)" not in text or "Draft reply" in text:
        return "with GENERATION_ENABLED off the page still asks the model, or does not say the assist is off"
    if "ev-documents-1" not in text:
        return "with GENERATION_ENABLED off the evidence panel is gone"
    e.stop_app()
    if not e.start_app(MODEL_BASE_URL="http://127.0.0.1:1/v1"):
        return "the page did not start with the model endpoint unreachable"
    status, text = e.get("/tickets/TKT-48213")
    e.stop_app()
    if not e.start_app():
        return "the page did not start again"
    if status != 200:
        return f"with the model endpoint out the page answered {status}, not 200"
    return need(text, "<h2>Evidence</h2>", "ev-documents-1", "No model answer")


def part_usage(e: Env) -> str | None:
    rows = e.sql("SELECT ticket_id, event FROM usage_events WHERE event = 'draft_offered' ORDER BY id")
    if rows is None:
        return "the usage events could not be read"
    offered = {r[0] for r in rows}
    if "TKT-48213" not in offered:
        return "no draft_offered event was recorded for TKT-48213"
    wrong = sorted(offered & {"TKT-44005", "TKT-48590", "TKT-44026"})
    return None if not wrong else "a draft_offered event was recorded for a ticket that was routed to a person: " + ", ".join(wrong)


# --- optional ---------------------------------------------------------------------------------------------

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


def part_search(e: Env) -> str | None:
    script = e.root / "m10" / "compare_search.py"
    if not script.is_file():
        return "m10/compare_search.py is missing (make restore-m10 brings it back)"
    p = e.run(str(script), "--json")
    if p.returncode != 0:
        return "m10/compare_search.py did not run: " + (p.stderr.strip().splitlines() or ["no error text"])[-1]
    got = json.loads(p.stdout)
    if got["cases"] != 20 or got["keyword"] <= 0:
        return "the keyword search no longer scores the twenty tickets"
    if got["ranked"] <= 0:
        return "the ranked search finds nothing yet: write the body of ranked() in m10/compare_search.py"
    f = fields(e.root / "m10" / "search-decision.md")
    if f.get("decision", "").lower() not in ("keyword", "ranked", "embeddings"):
        return "m10/search-decision.md needs a line 'Decision:' with one of: keyword, ranked, embeddings"
    missing = [k for k in ("why", "what both miss") if not filled(f.get(k), 6)]
    return None if not missing else "m10/search-decision.md is not filled in: " + ", ".join(missing)


def part_live(e: Env) -> str | None:
    f = fields(e.root / "m10" / "live-notes.md")
    if not re.fullmatch(r"\d+ of \d+", f.get("usable answers", "")):
        return "m10/live-notes.md needs a line 'Usable answers:' such as '2 of 3'"
    missing = [k for k in ("endpoint", "difference seen", "what the page does with a bad answer") if not filled(f.get(k), 3)]
    return None if not missing else "m10/live-notes.md is not filled in: " + ", ".join(missing)


GROUPS = {
    "core": [("tests", part_tests), ("draft", part_draft), ("structured", part_structured), ("citations", part_citations),
             ("conflict", part_conflict), ("thin", part_thin), ("fallback", part_fallback), ("usage", part_usage)],
    "search": [("search", part_search)],
    "live": [("live", part_live)],
}
START_HINT = {"ticketing": "make m10-mocks", "model": "make m10-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m10-assist: usage: check_m10.py [core|search|live] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m10-assist: use core, search or live")
        return 2
    final = FINAL[which]
    needs = ["postgres", "ticketing", "model"] if which == "core" else []
    down = [s for s in needs if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    if which == "core" and services.reachable("app"):
        print(f"SKIP {final}: port {APP_PORT} is in use. Stop your own copy of the page (Ctrl+C in its terminal); this check starts its own.")
        return 2
    if not (root / "app" / "ai").is_dir():
        print(f"SKIP {final}: there is no app/ai in {root}")
        return 2
    e = Env(root)
    failed = []
    try:
        if which == "core" and not e.prepare():
            print(f"SKIP {final}: the tables could not be created or the tickets could not be synced")
            return 2
        if which == "core" and not e.start_app():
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
        if which == "core":
            services.send_fault("ticketing", "off")
            services.send_fault("model", "off")
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
