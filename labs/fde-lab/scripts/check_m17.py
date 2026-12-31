"""Check the module 17 work.

Usage: uv run python scripts/check_m17.py [core|docs|health] [--root DIR]   (default: core)

core     tests      the module's tests pass (the two rules, the timeline, the page with the stale-copy rule)
         timeline   the incident is injected: the scheduled sync fails with four list reads that all answered 429, /health still says
                    ok, availability is still 100%, the stale-data alert fires, and `timeline` says so
         affected   `affected` lists every ticket that was shown a draft from a copy older than 60 minutes, and no other
         contain    with generation switched off every page says the assist is switched off
         recover    `recover` ends in "recovered yes", and with generation on again the pages offer drafts from current copies
         refusal    the same incident again: no page offers a draft from an old copy, and at least one says so
docs     (optional) the three documents in DIR/deliverables/support pass their checks, the review names a regression test that exists
         in the app's tests, and a document with a blame word fails
health   (optional) with HEALTH_CHECKS_DATA on, /health says degraded during the incident and ok after recovery

The core needs the lab database (5460), the sandbox ticketing API (8610) and the model endpoint (8613). The check starts its own copy of
the page on port 8600 (so 8600 must be free) with its spans in a scratch file, EMPTIES the approvals, the audit records, the notes and the
release runs, and reloads the plans and articles (never the customer's data). It switches the sandbox's 429 off and generation on again at the end.
Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m17-..., FAIL m17-...: ... or SKIP m17-...: ...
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
FINAL = {"core": "m17-incident", "docs": "m17-documents", "health": "m17-health"}
TESTS = ("app/tests/test_incident_rules.py", "app/tests/test_incident_timeline.py", "app/tests/test_incident_page.py")
LIMIT = 60
UNPROTECTED = "100000"  # minutes: the page's limit while the first incident plays out, so no copy is refused but the copy age is still recorded
ROW = re.compile(r"^(TKT-\d{5})\s+(\d+)\s+(.*\S)\s*$")
KINDS = ("incident-initial", "incident-recovery", "pir")


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m17check-"))
        self.traces = self.tmp / "traces.jsonl"
        base = {k: os.environ[k] for k in ("HOME", "PATH", "TERM", "LANG") if k in os.environ}
        self.env = {**base, "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1", "TICKETING_API_TOKEN": TOKEN,
                    "TICKETING_BASE_URL": f"http://127.0.0.1:{services.port_of('ticketing')}",
                    "APP_LOG_FILE": str(self.tmp / "app.log"), "TRACE_FILE": str(self.traces), "PROBE_PORT": str(APP_PORT),
                    "APP_DB_DSN": f"postgresql://lab:lab@127.0.0.1:{services.port_of('postgres')}/fde",
                    "MODEL_BASE_URL": f"http://127.0.0.1:{services.port_of('model')}/v1", "MODEL_API_KEY": "lab-model-key-not-real",
                    "MODEL_NAME": "recorded", "GENERATION_ENABLED": "on", "EXTERNAL_MODEL_CALLS": "on"}
        self.server: subprocess.Popen | None = None

    def run(self, *args: str, timeout: int = 180, **extra) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=self.root, env={**self.env, **extra}, capture_output=True, text=True, timeout=timeout)

    def incident(self, *args: str, timeout: int = 300) -> subprocess.CompletedProcess:
        return self.run("-m", "app.incident", *args, timeout=timeout)

    def observe(self, *args: str, timeout: int = 180) -> subprocess.CompletedProcess:
        return self.run("-m", "app.observe", *args, timeout=timeout)

    def prepare(self) -> bool:
        """Tables, plans and articles loaded, notes, approvals, audit records and release runs empty, all tickets synced, no spans yet."""
        services.send_fault("ticketing", "off")
        services.send_fault("model", "off")
        self.sandbox("POST", "/_lab/reset")
        steps = [("-m", "app.connector", "migrate"), ("-m", "app.evidence", "migrate"), ("-m", "app.ai", "migrate"),
                 ("-m", "app.actions", "migrate"), ("-m", "app.authz", "migrate"), ("-m", "app.release", "migrate"),
                 ("-m", "app.connector", "sync", "--full"), ("-m", "app.observe", "reset")]
        return all(any(self.run(*s).returncode == 0 for _ in range(3)) for s in steps)

    def start_app(self, limit: str | None = None) -> bool:
        """Start the page. `limit` is its STALE_COPY_LIMIT_MINUTES (None: the default, 60). The incident commands keep the default, so
        their reading of "older than the limit" stays 60 minutes whatever the page was started with."""
        log = (self.tmp / "server.log").open("ab")
        env = {**self.env, "STALE_COPY_LIMIT_MINUTES": limit} if limit else self.env
        self.server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(APP_PORT), "--log-level", "warning"],
                                       cwd=self.root, env=env, stdout=log, stderr=log)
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

    def health(self) -> dict | None:
        status, body = self.call("GET", "/health")
        try:
            return json.loads(body) if status == 200 else None
        except ValueError:
            return None

    def sandbox(self, method: str, path: str):
        try:
            c = http.client.HTTPConnection("127.0.0.1", services.port_of("ticketing"), timeout=10)
            c.request(method, path, headers={"Authorization": f"Bearer {TOKEN}"})
            c.getresponse().read()
        except OSError:
            pass

    def spans(self) -> list[dict]:
        if not self.traces.is_file():
            return []
        return [json.loads(l) for l in self.traces.read_text().splitlines() if l.strip()]

    def traffic(self, *args: str) -> tuple[subprocess.CompletedProcess, dict[str, str]]:
        """The rows of a `traffic` or `inject` table as {ticket: what the page showed}."""
        p = self.incident(*args)
        return p, {m.group(1): m.group(3) for l in p.stdout.splitlines() if (m := ROW.match(l))}

    def switch(self, value: str) -> bool:
        return self.run("-m", "app.ai", "switch", "GENERATION_ENABLED", value).returncode == 0


def last(p: subprocess.CompletedProcess) -> str:
    return (p.stdout.strip().splitlines() or p.stderr.strip().splitlines() or ["no output"])[-1]


def old_drafts(spans: list[dict]) -> set[str]:
    """Tickets shown a draft from a copy older than the limit, counted here without the learner's function."""
    return {s["attrs"]["fde.ticket_id"] for s in spans if s["name"] == "assist" and s["attrs"].get("fde.ai.decision") == "draft"
            and s["attrs"].get("fde.copy_age_minutes", 0) > LIMIT}


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=600)
    return None if p.returncode == 0 else f"the tests fail ({last(p)})"


def part_timeline(e: Env) -> str | None:
    p, rows = e.traffic("inject")
    if p.returncode != 0 or len(rows) != 7:
        return f"`incident inject` should open seven tickets and end well ({last(p)})"
    spans = e.spans()
    failed = [s for s in spans if s["name"] == "connector sync" and s["status"] == "error"]
    if len(failed) != 1:
        return f"the scheduled sync should leave one failed sync span, found {len(failed)}"
    reads = [s for s in spans if s["correlation_id"] == failed[0]["correlation_id"] and s["name"] == "GET /tickets"
             and s["attrs"].get("http.response.status_code") == 429 and s["status"] == "error"]
    if len(reads) != 4:
        return f"the failed sync should hold four list reads that answered 429 (an error span each), found {len(reads)}"
    h = e.health()
    if h is None or h.get("status") != "ok":
        return f"/health should still say ok during the incident, it said {h}"
    m = e.observe("report", "--json")
    try:
        availability = json.loads(m.stdout)["measures"]["availability_pct"]
    except (ValueError, KeyError):
        return "`observe report --json` did not print the measures"
    if availability != 100.0:
        return f"availability should stay 100.0 during the incident, it was {availability}"
    p = e.observe("alert")
    if p.returncode != 1 or "ALERT stale-data" not in p.stdout:
        return f"the stale-data alert should fire during the incident (exit {p.returncode}: {last(p)})"
    p = e.incident("timeline")
    if p.returncode != 0 or "4 of 4 list reads answered 429" not in p.stdout or "offered a draft" not in p.stdout:
        return f"`incident timeline` should show the failed sync and the drafts from an old copy ({last(p)})"
    return None


def part_affected(e: Env) -> str | None:
    want = old_drafts(e.spans())
    if not want:
        return "no page offered a draft from an old copy, so there is nothing to list (the incident did not play out)"
    p = e.incident("affected")
    got = set(re.findall(r"^(TKT-\d{5})\s", p.stdout, re.M))
    if p.returncode != 0 or got != want:
        return f"`incident affected` should list exactly {sorted(want)}, it listed {sorted(got)} (exit {p.returncode})"
    return None


def part_contain(e: Env) -> str | None:
    if not e.switch("off"):
        return "`app.ai switch GENERATION_ENABLED off` failed"
    p, rows = e.traffic("traffic", "--as", "tomas")
    if p.returncode != 0 or len(rows) != 7 or set(rows.values()) != {"assist switched off"}:
        return f"with generation off every page should say the assist is switched off ({sorted(set(rows.values()))})"
    return None


def part_recover(e: Env) -> str | None:
    p = e.incident("recover")
    if p.returncode != 0 or not re.search(r"recovered\s+yes", p.stdout):
        return f"`incident recover` should end with recovered yes ({last(p)})"
    if not e.switch("on"):
        return "`app.ai switch GENERATION_ENABLED on` failed"
    p, rows = e.traffic("traffic", "--as", "tomas")
    if p.returncode != 0 or "draft offered" not in rows.values() or "no draft: copy too old" in rows.values():
        return f"after recovery the pages should offer drafts from current copies ({sorted(set(rows.values()))})"
    return None


def part_refusal(e: Env) -> str | None:
    # The first incident played out on a page that was not yet protected: its limit was set far above any copy age, so the copy age is
    # still written to the spans and the drafts go out, as they did in the field. Now the page starts again with the real limit (60).
    e.stop_app()
    if not e.start_app():
        return "the page did not start again with the default limit of 60 minutes"
    before = len(e.spans())
    p, rows = e.traffic("inject")
    if len(rows) != 7:
        return f"`incident inject` should open seven tickets ({last(p)})"
    new = e.spans()[before:]
    drafts = old_drafts(new)
    if drafts or "draft offered" in rows.values():
        return f"the same incident again should offer no draft from an old copy (rule not in force): {sorted(drafts)}"
    if "no draft: copy too old" not in rows.values():
        return f"at least one page should say no draft because the copy is too old ({sorted(set(rows.values()))})"
    p = e.incident("recover")
    return None if p.returncode == 0 else f"`incident recover` after the second incident: {last(p)}"


# --- optional ---------------------------------------------------------------------------------------------

def part_docs(e: Env) -> str | None:
    base = e.root / "deliverables" / "support"
    texts = {}
    for kind in KINDS:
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
    blamed = texts["incident-recovery"] + "\n\nThe analyst was careless and it is their fault.\n"
    if docs.check_text(docs.load_spec("support", "incident-recovery"), blamed).ok:
        return "a document with blame wording should fail its check"
    return None


def part_health(e: Env) -> str | None:
    p = e.run("-m", "pytest", "app/tests/test_incident_health.py", "-q", "-p", "no:cacheprovider")
    if p.returncode != 0:
        return f"the health verdict tests fail ({last(p)})"
    h = e.health()
    if h is None or h.get("status") != "ok":
        return f"before the incident /health should say ok ({h})"
    if e.incident("inject").returncode != 0:
        return "`incident inject` failed"
    h = e.health()
    if h is None or h.get("status") != "degraded":
        return f"during the incident /health should say degraded when it asks about the data ({h})"
    if e.incident("recover").returncode != 0:
        return "`incident recover` failed"
    h = e.health()
    return None if h and h.get("status") == "ok" else f"after recovery /health should say ok again ({h})"


GROUPS = {
    "core": [("tests", part_tests), ("timeline", part_timeline), ("affected", part_affected), ("contain", part_contain),
             ("recover", part_recover), ("refusal", part_refusal)],
    "docs": [("documents", part_docs)],
    "health": [("health", part_health)],
}
NEEDS = ("postgres", "ticketing", "model")
START_HINT = {"ticketing": "make m17-mocks", "model": "make m17-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m17-incident: usage: check_m17.py [core|docs|health] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m17-incident: use core, docs or health")
        return 2
    final = FINAL[which]
    if which == "docs":  # the documents need no running service
        e = Env(root)
        problem = part_docs(e)
        print(f"FAIL documents: {problem}" if problem else "PASS documents")
        print(f"FAIL {final}: not yet right: documents" if problem else f"PASS {final}")
        return 1 if problem else 0
    down = [s for s in NEEDS if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    if services.reachable("app"):
        print(f"SKIP {final}: port {APP_PORT} is in use. Stop the page first (Ctrl+C in its terminal): the check starts its own copy")
        return 2
    if not (root / "app" / "incident").is_dir():
        print(f"SKIP {final}: there is no app/incident in {root}")
        return 2
    e = Env(root)
    if which == "health":
        e.env["HEALTH_CHECKS_DATA"] = "on"
    failed = []
    try:
        if not e.prepare():
            print(f"SKIP {final}: the tables could not be created or the tickets could not be synced")
            return 2
        # core: the first incident must play out on a page that has no stale-copy rule in force (a limit no copy reaches); `refusal` restarts it
        if not e.start_app(UNPROTECTED if which == "core" else None):
            print(f"SKIP {final}: the page did not start on port {APP_PORT}")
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
        e.sandbox("POST", "/_lab/reset")       # also switches the 429 off
        services.send_fault("ticketing", "off")
        services.send_fault("model", "off")
        e.run("-m", "app.ai", "migrate")       # generation back on
        e.run("-m", "app.release", "migrate")  # runs emptied
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
