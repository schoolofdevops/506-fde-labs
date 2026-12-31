"""Check the module 16 work.

Usage: uv run python scripts/check_m16.py [core|browser|metrics] [--root DIR]   (default: core)

core     tests      the module's tests pass (the two rules, the spans, the report, the privacy scan, the metric instruments)
         trace      one request opened as a browser leaves spans on all five boundaries (browser, api, connector, database, model), in one
                    trace, under the one correlation ID that was sent, and `trace` prints them
         privacy    a request that carries a secret in two headers leaves that value in no span and no log, and `observe check` passes
         measures   the seven labelled tickets and one accepted draft give the report its numbers (requests, availability, model spend,
                    abstentions, accepted drafts), and three hours later every synced ticket is stale
         alert      with nothing wrong there is no alert; three hours on the stale-data alert fires and says what to decide; with the model
                    endpoint slowed the latency alert fires
browser  (optional) a request without a traceparent leaves two traces under one correlation ID; with it, one trace
metrics  (optional) the page's metric instruments count the requests that were made

The core needs the lab database (5460), the sandbox ticketing API (8610) and the model endpoint (8613). The check starts its own copy of
the page on port 8600 (so 8600 must be free) with its spans in a scratch file, EMPTIES the approvals, the audit records, the notes and the
release runs, and reloads the plans and articles (never the customer's data).
Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m16-..., FAIL m16-...: ... or SKIP m16-...: ...
--root DIR checks the app in DIR/app instead of this folder.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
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
FINAL = {"core": "m16-observability", "browser": "m16-browser", "metrics": "m16-metrics"}
TESTS = ("app/tests/test_observe_rules.py", "app/tests/test_observe_tracing.py", "app/tests/test_observe_report.py",
         "app/tests/test_observe_privacy.py", "app/tests/test_observe_meter.py", "app/tests/test_observe_page.py", "app/tests/test_observe_wording.py")
TICKET = "TKT-48213"
CANARY = "m16-canary-value"
BOUNDARIES = ("browser", "api", "connector", "database", "model")
HOME = {"tomas": "corvane", "anjali": "corvane", "farah": "corvane", "kenji": "corvane"}


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m16check-"))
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

    def call(self, method: str, path: str, user: str | None = None, headers: dict | None = None) -> tuple[int, str]:
        h = dict(headers or {})
        if user:
            h["X-Lab-User"], h["X-Lab-Tenant"] = user, HOME[user]
        try:
            c = http.client.HTTPConnection("127.0.0.1", APP_PORT, timeout=60)
            c.request(method, path, headers=h)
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

    def spans(self, correlation_id: str) -> list[dict]:
        if not self.traces.is_file():
            return []
        rows = [json.loads(l) for l in self.traces.read_text().splitlines() if l.strip()]
        return [s for s in rows if s["correlation_id"] == correlation_id]

    def measures(self, *extra: str) -> dict | None:
        p = self.observe("report", "--json", *extra)
        try:
            return json.loads(p.stdout)["measures"] if p.returncode == 0 else None
        except (ValueError, KeyError):
            return None


def last(p: subprocess.CompletedProcess) -> str:
    return (p.stdout.strip().splitlines() or p.stderr.strip().splitlines() or ["no output"])[-1]


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=600)
    return None if p.returncode == 0 else f"the tests fail ({last(p)})"


def part_trace(e: Env) -> str | None:
    p = e.observe("request", TICKET, "--as", "tomas", "--id", "m16-check-1")
    if p.returncode != 0:
        return f"`observe request` failed: {last(p)}"
    spans = e.spans("m16-check-1")
    got = {s["boundary"] for s in spans}
    if not set(BOUNDARIES) <= got:
        return f"the spans of one request should cover {', '.join(BOUNDARIES)}; missing: {', '.join(b for b in BOUNDARIES if b not in got)}"
    if len({s["trace_id"] for s in spans}) != 1:
        return f"the spans of one request are in {len({s['trace_id'] for s in spans})} traces: the traceparent did not carry the trace on"
    ids = {s["span_id"] for s in spans}
    if sum(1 for s in spans if s["parent_id"] not in ids) != 1:
        return "the spans of one request should hang from one root (the browser span)"
    p = e.observe("trace", "m16-check-1")
    if p.returncode != 0 or "boundaries: browser, api, connector, database, model" not in p.stdout:
        return f"`observe trace` should print all five boundaries ({last(p)})"
    return None


def part_privacy(e: Env) -> str | None:
    status, _ = e.call("GET", f"/tickets/{TICKET}", "tomas", {"Authorization": f"Bearer {CANARY}", "X-Canary": CANARY, "X-Correlation-ID": "m16-canary-1"})
    if status != 200:
        return f"the page answered {status} to the request with the canary headers"
    for name in ("traces.jsonl", "app.log"):
        f = e.tmp / name
        if f.is_file() and CANARY in f.read_text():
            return f"the value of a request header was written to {name}"
    p = e.observe("check")
    return None if p.returncode == 0 and "PASS observe-privacy" in p.stdout else f"`observe check` failed: {last(p)}"


def part_measures(e: Env) -> str | None:
    p = e.observe("traffic", "--as", "tomas", timeout=300)
    if p.returncode != 0:
        return f"opening the labelled tickets as tomas: {last(p)}"
    p = e.observe("outcome", TICKET, "accepted", "--as", "tomas")
    if p.returncode != 0 or "303" not in p.stdout:
        return f"recording an accepted draft: {last(p)}"
    m = e.measures()
    if m is None:
        return "`observe report --json` did not print the measures"
    if m["requests"] < 9 or m["availability_pct"] != 100.0:
        return f"after nine or more good requests availability should be 100.0 (requests {m['requests']}, availability {m['availability_pct']})"
    if m["model_calls"] < 2 or m["spend_units"] <= 0:
        return f"the model calls and their spend should be counted (calls {m['model_calls']}, spend {m['spend_units']})"
    if m["abstentions"] < 1 or m["accepted"] != 1:
        return f"at least one abstention and exactly one accepted draft were expected (abstentions {m['abstentions']}, accepted {m['accepted']})"
    if m["synced"] is None or m["synced"] < 1 or m["stale"] != 0:
        return f"right after a sync nothing should be stale (stale {m['stale']} of {m['synced']})"
    later = e.measures("--hours-later", "3")
    if later is None or later["stale"] != later["synced"]:
        return f"three hours later every synced ticket should be stale (stale {later and later['stale']} of {later and later['synced']})"
    return None


def part_alert(e: Env) -> str | None:
    p = e.observe("alert")
    if p.returncode != 0 or "OK no alert" not in p.stdout:
        return f"with nothing wrong there should be no alert (exit {p.returncode}: {last(p)})"
    p = e.observe("alert", "--hours-later", "3")
    if p.returncode != 1 or "ALERT stale-data" not in p.stdout or "to decide" not in p.stdout:
        return f"three hours on the stale-data alert should fire and say what to decide (exit {p.returncode}: {last(p)})"
    if services.send_fault("model", "slow_ms:1500")[0] != "ok":
        return "the model endpoint did not take the slow_ms fault"
    p = e.observe("traffic", "--as", "tomas", timeout=300)
    if p.returncode != 0:
        return f"opening the labelled tickets with the model endpoint slowed: {last(p)}"
    p = e.observe("alert")
    if p.returncode != 1 or "ALERT latency" not in p.stdout:
        return f"with the model endpoint slowed the latency alert should fire (exit {p.returncode}: {last(p)})"
    return None


# --- optional ---------------------------------------------------------------------------------------------

def part_browser(e: Env) -> str | None:
    if e.observe("request", TICKET, "--as", "tomas", "--id", "m16-opt-2", "--no-traceparent").returncode != 0:
        return "the request without a traceparent failed"
    if len({s["trace_id"] for s in e.spans("m16-opt-2")}) != 2:
        return "without a traceparent the page should start its own trace, so two traces share the one correlation ID"
    if e.observe("request", TICKET, "--as", "tomas", "--id", "m16-opt-3").returncode != 0:
        return "the request with a traceparent failed"
    if len({s["trace_id"] for s in e.spans("m16-opt-3")}) != 1:
        return "with a traceparent the browser and the page should be one trace"
    return None


def part_metrics(e: Env) -> str | None:
    e.call("GET", f"/tickets/{TICKET}", "tomas")
    p = e.observe("metrics")
    return None if p.returncode == 0 and "app.requests" in p.stdout else f"`observe metrics` should list app.requests ({last(p)})"


GROUPS = {
    "core": [("tests", part_tests), ("trace", part_trace), ("privacy", part_privacy), ("measures", part_measures), ("alert", part_alert)],
    "browser": [("browser", part_browser)],
    "metrics": [("metrics", part_metrics)],
}
NEEDS = ("postgres", "ticketing", "model")
START_HINT = {"ticketing": "make m16-mocks", "model": "make m16-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m16-observability: usage: check_m16.py [core|browser|metrics] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m16-observability: use core, browser or metrics")
        return 2
    final = FINAL[which]
    down = [s for s in NEEDS if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    if services.reachable("app"):
        print(f"SKIP {final}: port {APP_PORT} is in use. Stop the page first (Ctrl+C in its terminal): the check starts its own copy")
        return 2
    if not (root / "app" / "observe").is_dir():
        print(f"SKIP {final}: there is no app/observe in {root}")
        return 2
    e = Env(root)
    failed = []
    try:
        if not e.prepare():
            print(f"SKIP {final}: the tables could not be created or the tickets could not be synced")
            return 2
        if not e.start_app():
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
