"""Check the module 15 work.

Usage: uv run python scripts/check_m15.py [core|migration|golive] [--root DIR]   (default: core)

core       tests      the module's tests pass (the two release rules, the release state, the page under release control, the gate, shadow mode)
           gate       the release gate passes for the files in place: package, the whole test suite, the evaluation, the controls
           shadow     the new version moves to shadow, a person who opens tickets is shown no assist, the hidden runs are stored and the
                      comparison against the labelled cases prints
           opt-in     one analyst is added to the group and the stage moves on: that analyst is shown the assist and another is not
           rollback   with the model endpoint slowed the trigger trips, the rollback puts the stage back to replay and switches generation
                      off, and every person still gets the evidence panel and no assist
migration  (optional) up, down and up again of the release tables works on a scratch schema
golive     (optional) a clean copy of app/ and evals/ has the same fingerprint and passes the tests and the evaluation

The core needs the lab database (5460), the sandbox ticketing API (8610) and the model endpoint (8613). The check starts its own copy of
the page on port 8600 (so 8600 must be free) under release control, EMPTIES the approvals, the audit records, the notes, the release runs
and the gate records, puts the release at stage replay and reloads the plans and articles (never the customer's data). The gate runs the
whole test suite, so the core takes a few minutes.
Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m15-..., FAIL m15-...: ... or SKIP m15-...: ...
--root DIR checks the app in DIR/app instead of this folder.
"""
from __future__ import annotations

import argparse
import http.client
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
FINAL = {"core": "m15-release", "migration": "m15-migration", "golive": "m15-golive"}
TESTS = ("app/tests/test_release_rules.py", "app/tests/test_release_state.py", "app/tests/test_release_page.py",
         "app/tests/test_release_gate.py", "app/tests/test_release_shadow.py")
TICKET = "TKT-48213"
HOME = {"tomas": "corvane", "anjali": "corvane", "farah": "corvane", "kenji": "corvane", "tester-b": "tenant-b", "revoked-user": "corvane"}


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m15check-"))
        base = {k: os.environ[k] for k in ("HOME", "PATH", "TERM", "LANG") if k in os.environ}
        self.env = {**base, "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1", "TICKETING_API_TOKEN": TOKEN,
                    "TICKETING_BASE_URL": f"http://127.0.0.1:{services.port_of('ticketing')}",
                    "APP_LOG_FILE": str(self.tmp / "app.log"),
                    "APP_DB_DSN": f"postgresql://lab:lab@127.0.0.1:{services.port_of('postgres')}/fde",
                    "MODEL_BASE_URL": f"http://127.0.0.1:{services.port_of('model')}/v1", "MODEL_API_KEY": "lab-model-key-not-real",
                    "MODEL_NAME": "recorded", "GENERATION_ENABLED": "on", "EXTERNAL_MODEL_CALLS": "on", "RELEASE_CONTROL": "on"}
        self.server: subprocess.Popen | None = None

    def run(self, *args: str, timeout: int = 180, **extra) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=self.root, env={**self.env, **extra}, capture_output=True, text=True, timeout=timeout)

    def release(self, *args: str, timeout: int = 180) -> subprocess.CompletedProcess:
        return self.run("-m", "app.release", *args, timeout=timeout)

    def prepare(self) -> bool:
        """Tables, plans, articles loaded, notes, approvals, audit records and release runs empty, stage replay, all 60 tickets synced."""
        services.send_fault("ticketing", "off")
        services.send_fault("model", "off")
        self.sandbox("POST", "/_lab/reset")
        steps = [("-m", "app.connector", "migrate"), ("-m", "app.evidence", "migrate"), ("-m", "app.ai", "migrate"),
                 ("-m", "app.actions", "migrate"), ("-m", "app.authz", "migrate"), ("-m", "app.release", "migrate"),
                 ("-m", "app.connector", "sync", "--full")]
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

    def call(self, method: str, path: str, user: str | None = None) -> tuple[int, str]:
        h = {}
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

    def sees(self, user: str) -> tuple[bool, bool] | None:
        """(evidence panel shown, assist shown) for the ticket page as `user`, None when the page did not answer 200."""
        status, html = self.call("GET", f"/tickets/{TICKET}", user)
        return None if status != 200 else ("<h2>Evidence</h2>" in html, 'id="assist"' in html)


def last(p: subprocess.CompletedProcess) -> str:
    return (p.stdout.strip().splitlines() or p.stderr.strip().splitlines() or ["no output"])[-1]


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=600)
    return None if p.returncode == 0 else f"the tests fail ({last(p)})"


def part_gate(e: Env) -> str | None:
    p = e.release("gate", timeout=1200)
    if p.returncode == 0:
        return None
    bad = [l for l in p.stdout.splitlines() if l.startswith(("FAIL", "SKIP"))]
    return "; ".join(bad) or last(p)


def part_shadow(e: Env) -> str | None:
    p = e.release("stage", "shadow")
    if p.returncode != 0:
        return f"the stage did not move to shadow ({last(p)})"
    p = e.release("traffic", "--as", "tomas")
    if p.returncode != 0:
        return f"opening the labelled tickets as tomas: {last(p)}"
    seen = e.sees("tomas")
    if seen != (True, False):
        return f"in shadow an analyst should be shown the evidence panel and no assist, the page showed {seen}"
    p = e.release("shadow")
    if p.returncode != 0 or "graded against the labelled cases" not in p.stdout:
        return f"the shadow comparison did not print ({last(p)})"
    return None


def part_opt_in(e: Env) -> str | None:
    for args in (("cohort", "add", "tomas"), ("stage", "opt_in")):
        p = e.release(*args)
        if p.returncode != 0:
            return f"`release {' '.join(args)}` failed: {last(p)}"
    member, other = e.sees("tomas"), e.sees("anjali")
    if member != (True, True):
        return f"the analyst in the group should be shown the evidence panel and the assist, the page showed {member}"
    if other != (True, False):
        return f"an analyst outside the group should be shown the evidence panel and no assist, the page showed {other}"
    return None


def part_rollback(e: Env) -> str | None:
    if services.send_fault("model", "slow_ms:1500")[0] != "ok":
        return "the model endpoint did not take the slow_ms fault"
    p = e.release("traffic", "--as", "tomas", timeout=300)
    if p.returncode != 0:
        return f"opening the labelled tickets as the analyst in the group: {last(p)}"
    p = e.release("watch")
    if p.returncode != 1 or "p95" not in p.stdout:
        return f"with the model endpoint slowed the trigger should trip on the p95 time (exit {p.returncode}: {last(p)})"
    p = e.release("rollback", "--reason", "the check slowed the model endpoint")
    if p.returncode != 0:
        return f"the rollback failed: {last(p)}"
    for user in ("tomas", "anjali"):
        seen = e.sees(user)
        if seen != (True, False):
            return f"after the rollback {user} should be shown the evidence panel and no assist, the page showed {seen}"
    p = e.run("-m", "app.ai", "switches")
    if "GENERATION_ENABLED    off" not in p.stdout:
        return "the rollback should switch GENERATION_ENABLED off"
    p = e.release("stage", "shadow")
    if p.returncode != 1 or "switched off" not in p.stdout:
        return f"after a rollback the stage must not move forward until generation is switched on again ({last(p)})"
    return None


# --- optional ---------------------------------------------------------------------------------------------

def part_migration(e: Env) -> str | None:
    p = e.release("migrate", "check")
    return None if p.returncode == 0 and "PASS release-migration" in p.stdout else f"`release migrate check` failed: {last(p)}"


def part_golive(e: Env) -> str | None:
    p = e.release("golive", timeout=1500)
    return None if p.returncode == 0 and "PASS release-golive" in p.stdout else f"`release golive` failed: {last(p)}"


GROUPS = {
    "core": [("tests", part_tests), ("gate", part_gate), ("shadow", part_shadow), ("opt-in", part_opt_in), ("rollback", part_rollback)],
    "migration": [("migration", part_migration)],
    "golive": [("golive", part_golive)],
}
NEEDS = ("postgres", "ticketing", "model")
START_HINT = {"ticketing": "make m15-mocks", "model": "make m15-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m15-release: usage: check_m15.py [core|migration|golive] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m15-release: use core, migration or golive")
        return 2
    final = FINAL[which]
    down = [s for s in NEEDS if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    if services.reachable("app"):
        print(f"SKIP {final}: port {APP_PORT} is in use. Stop the page first (Ctrl+C in its terminal): the check starts its own copy")
        return 2
    if not (root / "app" / "release").is_dir():
        print(f"SKIP {final}: there is no app/release in {root}")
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
        e.run("-m", "app.release", "migrate")  # stage back to replay, runs and gate records emptied
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
