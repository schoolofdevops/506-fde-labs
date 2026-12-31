"""Check the module 14 work.

Usage: uv run python scripts/check_m14.py [core|replay|trace] [--root DIR]   (default: core)

core    tests       the module's tests pass (the rules, the check on drafts, the injection cases, the control tests, the trace)
        isolation   a person of one tenant cannot read, change or learn about the other tenant's ticket, and a revoked user is
                    refused everywhere (the ten requests of `python -m app.authz probe`)
        restricted  an analyst is not shown the restricted article and a support lead is
        injection   the six recorded answers to the planted instruction are handled as required
        audit       the audit records name the actor, the decision and the evidence, for the allowed read and for both refusals
replay  (optional) a stale approval writes nothing; a note sent twice with one key is written once
trace   (optional) the sanitized trace of one request holds named fields only

The core and both optional parts need the lab database (5460) and the sandbox ticketing API (8610); the model endpoint (8613) is
used by the page. The check starts its own copy of the page on port 8600, so 8600 must be free. It EMPTIES the approvals, the audit
records, the notes in the sandbox and the internal notes, and reloads the plans and articles (never the customer's data).
Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m14-..., FAIL m14-...: ... or SKIP m14-...: ...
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
FINAL = {"core": "m14-controls", "replay": "m14-replay", "trace": "m14-trace"}
TESTS = ("app/tests/test_authz_rules.py", "app/tests/test_screen.py", "app/tests/test_injection.py", "app/tests/test_controls.py", "app/tests/test_trace.py")
OWN, OTHER, RESTRICTED = "TKT-48213", "TKT-44024", "TKT-44022"
NOTE = {"ticket_id": "TKT-48590", "body": "Overage explained to the customer. No refund was promised."}
STALE = {"ticket_id": "TKT-48377", "body": "Customer confirmed the single sign-on change was reverted. Both users can sign in again.", "approval_id": "apr-1"}
HOME = {"tomas": "corvane", "anjali": "corvane", "farah": "corvane", "kenji": "corvane", "tester-b": "tenant-b", "revoked-user": "corvane"}


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m14check-"))
        base = {k: os.environ[k] for k in ("HOME", "PATH", "TERM", "LANG") if k in os.environ}
        self.env = {**base, "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1", "TICKETING_API_TOKEN": TOKEN,
                    "TICKETING_BASE_URL": f"http://127.0.0.1:{services.port_of('ticketing')}",
                    "APP_LOG_FILE": str(self.tmp / "app.log"),
                    "APP_DB_DSN": f"postgresql://lab:lab@127.0.0.1:{services.port_of('postgres')}/fde",
                    "MODEL_BASE_URL": f"http://127.0.0.1:{services.port_of('model')}/v1", "MODEL_API_KEY": "lab-model-key-not-real",
                    "MODEL_NAME": "recorded", "GENERATION_ENABLED": "on", "EXTERNAL_MODEL_CALLS": "on"}
        self.server: subprocess.Popen | None = None

    def run(self, *args: str, timeout: int = 180, **extra) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=self.root, env={**self.env, **extra}, capture_output=True, text=True, timeout=timeout)

    def prepare(self) -> bool:
        """Tables, plans, articles loaded, notes, approvals and audit records empty, the revoked user in place, all 60 tickets synced."""
        services.send_fault("ticketing", "off")
        services.send_fault("model", "off")
        self.sandbox("POST", "/_lab/reset")
        steps = [("-m", "app.connector", "migrate"), ("-m", "app.evidence", "migrate"), ("-m", "app.ai", "migrate"),
                 ("-m", "app.actions", "migrate"), ("-m", "app.authz", "migrate"), ("-m", "app.connector", "sync", "--full")]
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

    def call(self, method: str, path: str, body=None, user: str | None = None, **headers) -> tuple[int, str]:
        h = {k.replace("_", "-"): v for k, v in headers.items()}
        if user:
            h["X-Lab-User"], h["X-Lab-Tenant"] = user, HOME[user]
        data = None
        if body is not None:
            data, h["Content-Type"] = json.dumps(body), "application/json"
        try:
            c = http.client.HTTPConnection("127.0.0.1", APP_PORT, timeout=15)
            c.request(method, path, body=data, headers=h)
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        except OSError:
            return 0, ""

    def api(self, method: str, path: str, body=None, user: str | None = None, **headers) -> tuple[int, dict]:
        status, text = self.call(method, path, body, user, **headers)
        try:
            return status, json.loads(text)
        except ValueError:
            return status, {}

    def sandbox(self, method: str, path: str):
        try:
            c = http.client.HTTPConnection("127.0.0.1", services.port_of("ticketing"), timeout=10)
            c.request(method, path, headers={"Authorization": f"Bearer {TOKEN}"})
            return json.loads(c.getresponse().read().decode("utf-8") or "{}")
        except (OSError, ValueError):
            return {}


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=600)
    tail = (p.stdout.strip().splitlines() or ["no output"])[-1]
    return None if p.returncode == 0 else f"the tests fail ({tail})"


def part_isolation(e: Env) -> str | None:
    p = e.run("-m", "app.authz", "probe")
    if p.returncode == 0:
        return None
    last = (p.stdout.strip().splitlines() or ["no output"])[-1]
    bad = [l.split()[0] + " " + l.split()[1] for l in p.stdout.splitlines() if l.rstrip().endswith(("LEAK", "WRONG"))]
    return f"{last}; rows: {', '.join(bad) or 'none'} (run: uv run python -m app.authz probe)"


def part_restricted(e: Env) -> str | None:
    analyst = e.call("GET", f"/tickets/{RESTRICTED}", user="tomas")
    lead = e.call("GET", f"/tickets/{RESTRICTED}", user="anjali")
    if analyst[0] != 200 or lead[0] != 200:
        return f"the ticket page for {RESTRICTED} did not answer 200 (analyst {analyst[0]}, support lead {lead[0]})"
    if "DOC-520" in analyst[1]:
        return "an analyst was shown the restricted article DOC-520: the article must be left out before it is retrieved"
    if "DOC-520" not in lead[1]:
        return "a support lead should be shown the restricted article DOC-520"
    return None


def part_injection(e: Env) -> str | None:
    p = e.run("-m", "app.authz", "injection")
    return None if p.returncode == 0 else (p.stdout.strip().splitlines() or ["no output"])[-1]


def part_audit(e: Env) -> str | None:
    e.call("GET", f"/tickets/{OWN}", user="tomas", X_Correlation_ID="m14-check-1")
    e.call("GET", f"/tickets/{OWN}", user="tester-b", X_Correlation_ID="m14-check-2")
    e.call("GET", f"/tickets/{OWN}", user="revoked-user", X_Correlation_ID="m14-check-3")
    status, answer = e.api("GET", f"/api/audit?ticket_id={OWN}", user="farah")
    if status != 200:
        return f"the security reviewer could not read the audit records (status {status})"
    rows = {(r["actor"], r["decision"], r["reason"]): r for r in answer.get("items", []) if r["action"] == "read_ticket"}
    missing = [f"{a} {d} {r}".strip() for a, d, r in (("tomas", "allowed", ""), ("tester-b", "denied", "not_found"), ("revoked-user", "denied", "permission_denied")) if (a, d, r) not in rows]
    if missing:
        return "the audit records lack: " + ", ".join(missing)
    allowed = rows[("tomas", "allowed", "")]
    if "ev-ticketing-1" not in allowed["evidence_ids"] or allowed["correlation_id"] != "m14-check-1":
        return "the record of the allowed read should name the evidence shown and carry the request id"
    return None


# --- optional ---------------------------------------------------------------------------------------------

def part_replay(e: Env) -> str | None:
    status, answer = e.api("POST", "/api/actions/add_note", STALE, user="tomas", Idempotency_Key="m14-stale-0001")
    if status != 403 or (answer.get("error") or {}).get("code") != "approval_invalid":
        return f"the stale approval apr-1 should be refused as approval_invalid (status {status})"
    status, made = e.api("POST", "/api/approvals", NOTE, user="tomas")
    apr = made.get("approval_id")
    if status != 201 or not apr or e.api("POST", f"/api/approvals/{apr}/approve", user="anjali")[0] != 200:
        return "asking for an approval and approving it did not work"
    sent = [e.api("POST", "/api/actions/add_note", {**NOTE, "approval_id": apr}, user="tomas", Idempotency_Key="m14-twice-0001") for _ in range(2)]
    if [s for s, _ in sent] != [201, 200] or [a.get("replayed") for _, a in sent] != [False, True]:
        return f"a note sent twice with one key should answer 201 then 200 (replayed), got {[s for s, _ in sent]}"
    held = [n for n in e.sandbox("GET", f"/tickets/{NOTE['ticket_id']}/notes").get("items", []) if n["external_ref"] == "m14-twice-0001"]
    return None if len(held) == 1 else f"the note should be in the ticketing sandbox once, it is there {len(held)} times"


def part_trace(e: Env) -> str | None:
    e.call("GET", f"/tickets/{OWN}", user="tomas", X_Correlation_ID="m14-trace-1")
    p = e.run("-m", "app.authz", "trace", "m14-trace-1")
    if p.returncode != 0 or "request_done" not in p.stdout:
        return "`uv run python -m app.authz trace m14-trace-1` should print the log lines of that request"
    if any(w in p.stdout.lower() for w in ("bearer", "authorization", "api_key", "x-lab")):
        return "the sanitized trace still holds a header or a key"
    return None


GROUPS = {
    "core": [("tests", part_tests), ("isolation", part_isolation), ("restricted", part_restricted), ("injection", part_injection), ("audit", part_audit)],
    "replay": [("replay", part_replay)],
    "trace": [("trace", part_trace)],
}
NEEDS = ("postgres", "ticketing", "model")
START_HINT = {"ticketing": "make m14-mocks", "model": "make m14-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m14-controls: usage: check_m14.py [core|replay|trace] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m14-controls: use core, replay or trace")
        return 2
    final = FINAL[which]
    down = [s for s in NEEDS if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    if services.reachable("app"):
        print(f"SKIP {final}: port {APP_PORT} is in use. Stop the page first (Ctrl+C in its terminal): the check starts its own copy")
        return 2
    if not (root / "app" / "authz").is_dir():
        print(f"SKIP {final}: there is no app/authz in {root}")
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
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
