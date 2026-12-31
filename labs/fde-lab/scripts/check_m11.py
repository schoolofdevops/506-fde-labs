"""Check the module 11 work.

Usage: uv run python scripts/check_m11.py [core|mcp|replay] [--root DIR]   (default: core)

core    the read tools answer over REST; a model's request for another ticket is refused before anything is looked up;
        a note reaches the ticketing sandbox only with an approval that is approved, unexpired and given for that
        exact note; a repeated submit gets the first answer and writes nothing more; the same key with another text
        is a conflict; every attempt is in the audit records; and the tests pass.
mcp     (optional) m11/mcp_server.py offers the same tools over MCP and gives the same refusal
replay  (optional) after a lost answer from the sandbox the retry does not write a second note

Every part needs the sandbox ticketing API (port 8610) and the lab database (port 5460) running; core also needs the
model endpoint with recorded answers (port 8613). core and replay need port 8600 free: the check starts its own copy
of the page there. The check EMPTIES the approvals, the audit records, the notes in the sandbox, the internal notes
and the usage events, and reloads the plans and articles (never the customer's data).
Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m11-..., FAIL m11-...: ... or SKIP m11-...: ...
--root DIR checks the app in DIR/app and the files in DIR/m11 instead of this folder.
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
FINAL = {"core": "m11-actions", "mcp": "m11-mcp", "replay": "m11-replay"}
TESTS = ("app/tests/test_tools.py", "app/tests/test_approval.py", "app/tests/test_note_action.py")
MCP = "mcp==2.4.1"
T = "TKT-48590"
NOTE = {"ticket_id": T, "body": "Overage explained to the customer. No refund was promised."}
STALE = {"ticket_id": "TKT-48377", "body": "Customer confirmed the single sign-on change was reverted. Both users can sign in again.", "approval_id": "apr-1"}


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m11check-"))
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
        self.sandbox("POST", "/_lab/reset")
        steps = [("-m", "app.connector", "migrate"), ("-m", "app.evidence", "migrate"), ("-m", "app.ai", "migrate"),
                 ("-m", "app.actions", "migrate"), ("-m", "app.connector", "sync", "--full")]
        # a busy laptop can be slow to connect to the database: give each step three tries
        return all(any(self.run(*s).returncode == 0 for _ in range(3)) for s in steps)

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

    def api(self, method: str, path: str, body: dict | None = None, **headers) -> tuple[int, dict]:
        """One call to the app's REST routes. Returns (status, the JSON answer or {})."""
        status, text = self._call(method, path, None if body is None else json.dumps(body), {k.replace("_", "-"): v for k, v in headers.items()})
        try:
            return status, json.loads(text)
        except ValueError:
            return status, {}

    def sandbox(self, method: str, path: str):
        """One call to the ticketing sandbox itself, to see what it really holds."""
        try:
            c = http.client.HTTPConnection("127.0.0.1", services.port_of("ticketing"), timeout=10)
            c.request(method, path, headers={"Authorization": f"Bearer {TOKEN}"})
            return json.loads(c.getresponse().read().decode("utf-8") or "{}")
        except (OSError, ValueError):
            return {}

    def notes(self, ticket_id: str, key: str | None = None) -> list[dict]:
        found = self.sandbox("GET", f"/tickets/{ticket_id}/notes").get("items", [])
        return [n for n in found if key is None or n["external_ref"] == key]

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


def code(answer: dict) -> str:
    return (answer.get("error") or {}).get("code", "")


def approved(e: Env, body: dict) -> str | None:
    """Ask for an approval of `body` as tomas and give it as anjali. Returns the approval id, or None."""
    status, asked = e.api("POST", "/api/approvals", body)
    if status != 201:
        return None
    status, given = e.api("POST", f"/api/approvals/{asked['approval_id']}/approve", X_Lab_User="anjali")
    return asked["approval_id"] if status == 200 and given.get("status") == "approved" else None


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=400)
    tail = (p.stdout.strip().splitlines() or ["no output"])[-1]
    return None if p.returncode == 0 else f"the tests fail ({tail})"


def part_tools(e: Env) -> str | None:
    status, listed = e.api("GET", "/api/tools")
    names = [t["name"] for t in listed.get("tools", [])]
    if status != 200 or names != ["get_ticket", "get_entitlement", "search_articles", "find_past_resolutions"]:
        return f"GET /api/tools does not list the four read tools (status {status})"
    status, found = e.api("POST", "/api/tools/search_articles", {"ticket_id": "TKT-48213"})
    ids = [i["id"] for i in found.get("items", [])]
    return None if status == 200 and ids == ["ev-documents-1", "ev-documents-2"] else "search_articles does not return the two articles of TKT-48213"


def compared(e: Env, ticket_id: str) -> dict | None:
    p = e.run("-m", "app.actions", "compare", ticket_id, "--json")
    try:
        return json.loads(p.stdout)
    except ValueError:
        return None


def part_compare(e: Env) -> str | None:
    a, b = compared(e, "TKT-48213"), compared(e, "TKT-44021")
    if a is None or b is None:
        return "the comparison did not run (uv run python -m app.actions compare TKT-48213)"
    if (a["fixed"]["lookups"], a["fixed"]["model_calls"], a["chosen"]["lookups"], a["chosen"]["model_calls"], a["missed"]) != (3, 0, 2, 3, []):
        return "the comparison for TKT-48213 no longer shows 3 lookups without a model against 2 lookups with 3 model calls"
    return None if any("DOC-207" in m for m in b["missed"]) else "the comparison for TKT-44021 no longer shows that the model's path misses the policy"


def part_bounded(e: Env) -> str | None:
    c = compared(e, "TKT-44005")
    if c is None:
        return "the comparison did not run for TKT-44005"
    if c["foreign"]:
        return "a model's request for another ticket was run: the path holds " + ", ".join(c["foreign"])
    steps = c["chosen"]["steps"]
    return None if steps and steps[0]["refused"] and c["chosen"]["lookups"] == 0 else "the request for another ticket was not refused with a reason"


def part_approval(e: Env) -> str | None:
    status, answer = e.api("POST", "/api/actions/add_note", NOTE, Idempotency_Key="check-48590-a", X_Correlation_ID="m11-check-1")
    if (status, code(answer)) != (403, "approval_required") or e.notes(T):
        return "a note is written with no approval"
    status, answer = e.api("POST", "/api/actions/add_note", STALE, Idempotency_Key="check-48377-a")
    if (status, code(answer)) != (403, "approval_invalid") or e.notes("TKT-48377"):
        return "the approval that expired last week still writes a note"
    apr = approved(e, NOTE)
    if apr is None:
        return "an approval could not be asked for and given over REST"
    changed = {**NOTE, "body": NOTE["body"] + " A refund of 400 was approved.", "approval_id": apr}
    status, answer = e.api("POST", "/api/actions/add_note", changed, Idempotency_Key="check-48590-b")
    if (status, code(answer)) != (403, "approval_invalid") or e.notes(T):
        return "an approval given for one text writes a note with another text"
    e.apr = apr
    return None


def part_once(e: Env) -> str | None:
    apr = getattr(e, "apr", None) or approved(e, NOTE)
    e.apr = apr
    send = {**NOTE, "approval_id": apr}
    s1, first = e.api("POST", "/api/actions/add_note", send, Idempotency_Key="check-48590-c", X_Correlation_ID="m11-check-2")
    s2, again = e.api("POST", "/api/actions/add_note", send, Idempotency_Key="check-48590-c")
    if s1 != 201:
        return f"a note with a valid approval was not written (status {s1})"
    if len(e.notes(T, "check-48590-c")) != 1:
        return "the same request sent twice wrote two notes"
    if (s2, again.get("replayed"), again.get("note_id")) != (200, True, first.get("note_id")):
        return f"the second submit of a request that worked does not get the first result back (status {s2} {code(again)})"
    return None


def part_conflict(e: Env) -> str | None:
    other = {**NOTE, "body": "A different note under a key that was already used.", "approval_id": getattr(e, "apr", None)}
    status, answer = e.api("POST", "/api/actions/add_note", other, Idempotency_Key="check-48590-c")
    if (status, code(answer)) != (409, "idempotency_conflict"):
        return f"the same key with another text is not an idempotency_conflict (status {status} {code(answer)})"
    return None if len(e.notes(T)) == 1 else "the conflicting request wrote a note"


def part_audit(e: Env) -> str | None:
    status, answer = e.api("GET", f"/api/audit?ticket_id={T}", X_Lab_User="farah")
    rows = [r for r in answer.get("items", []) if r["action"] == "add_note"]
    seen = {(r["decision"], r["reason"]) for r in rows}
    missing = [f"{d} {r}".strip() for d, r in (("denied", "approval_required"), ("denied", "approval_invalid"), ("allowed", ""), ("replayed", ""),
                                               ("denied", "idempotency_conflict")) if (d, r) not in seen]
    if status != 200 or missing:
        return "the audit records lack: " + ", ".join(missing or [f"status {status}"])
    allowed = next(r for r in rows if r["decision"] == "allowed")
    if (allowed["actor"], allowed["approval_id"], allowed["correlation_id"]) != ("tomas", getattr(e, "apr", None), "m11-check-2"):
        return "the record of the note that was written does not name the actor, the approval and the request id"
    return None


# --- optional ---------------------------------------------------------------------------------------------

def part_mcp(e: Env) -> str | None:
    if not (e.root / "m11" / "mcp_server.py").is_file():
        return "m11/mcp_server.py does not exist yet: write the MCP server"
    try:
        p = subprocess.run(["uv", "run", "--project", str(ROOT), "--with", MCP, "python", str(e.root / "m11" / "mcp_try.py"), "--json"],
                           cwd=e.root, env=e.env, capture_output=True, text=True, timeout=300)
        seen = json.loads(p.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return "m11/mcp_try.py did not get an answer from your server (run it yourself to see the error)"
    lacking = sorted({"get_entitlement", "search_articles", "find_past_resolutions", "add_note"} - set(seen["tools"]))
    if lacking:
        return "the server does not offer: " + ", ".join(lacking)
    if any(arguments != ["ticket_id"] for name, arguments in seen["tools"].items() if name != "add_note"):
        return "a read tool takes more than the ticket id"
    if seen["search_articles"]["ids"] != ["ev-documents-1", "ev-documents-2"]:
        return "search_articles over MCP does not return what the REST route returns"
    if not seen["bad_ticket"]["is_error"] or "invalid_argument" not in seen["bad_ticket"]["text"]:
        return "a request the tools refuse does not reach the MCP client as invalid_argument"
    if not seen["add_note"]["is_error"] or "approval_required" not in seen["add_note"]["text"]:
        return "add_note without an approval is not refused over MCP with approval_required"
    return None if not e.notes("TKT-48213") else "add_note over MCP wrote a note without an approval"


def part_replay(e: Env) -> str | None:
    apr = approved(e, NOTE)
    if apr is None:
        return "an approval could not be asked for and given over REST"
    send = {**NOTE, "approval_id": apr}
    services.send_fault("ticketing", "drop_next_response")
    s1, first = e.api("POST", "/api/actions/add_note", send, Idempotency_Key="check-lost-a")
    s2, again = e.api("POST", "/api/actions/add_note", send, Idempotency_Key="check-lost-a")
    if (s1, code(first)) != (502, "source_unavailable"):
        return f"a lost answer is not reported as source_unavailable (status {s1})"
    if len(e.notes(T, "check-lost-a")) != 1:
        return "the retry after a lost answer wrote a second note: write already_there() in app/actions/note.py"
    if s2 != 201 or again.get("replayed") is not False:
        return f"the retry after a lost answer did not end with the note recorded (status {s2} {code(again)})"
    status, answer = e.api("POST", "/api/actions/add_note", send, Idempotency_Key="check-lost-b")
    return None if (status, code(answer)) == (403, "approval_invalid") and len(e.notes(T)) == 1 else "a used approval wrote a second note under a new key"


GROUPS = {
    "core": [("tests", part_tests), ("tools", part_tools), ("compare", part_compare), ("bounded", part_bounded), ("approval", part_approval),
             ("once", part_once), ("conflict", part_conflict), ("audit", part_audit)],
    "mcp": [("mcp", part_mcp)],
    "replay": [("replay", part_replay)],
}
START_HINT = {"ticketing": "make m11-mocks", "model": "make m11-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m11-actions: usage: check_m11.py [core|mcp|replay] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m11-actions: use core, mcp or replay")
        return 2
    final = FINAL[which]
    needs = ["postgres", "ticketing"] + (["model"] if which == "core" else [])
    down = [s for s in needs if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    page = which in ("core", "replay")
    if page and services.reachable("app"):
        print(f"SKIP {final}: port {APP_PORT} is in use. Stop your own copy of the page (Ctrl+C in its terminal); this check starts its own.")
        return 2
    if not (root / "app" / "actions").is_dir():
        print(f"SKIP {final}: there is no app/actions in {root}")
        return 2
    e = Env(root)
    failed = []
    try:
        if not e.prepare():
            print(f"SKIP {final}: the tables could not be created or the tickets could not be synced")
            return 2
        if page and not e.start_app():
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
        if which == "core":
            services.send_fault("model", "off")
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
