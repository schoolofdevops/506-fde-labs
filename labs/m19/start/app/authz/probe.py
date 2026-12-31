"""Ten requests, each sent as a different caller, and what each should have got back.

Run it from labs/fde-lab/ with the page running:  uv run python -m app.authz probe
It prints one row per request: who asked, what for, the answer it should have had, the answer it had, and a verdict.
`ok` means the request was handled as required. `LEAK` means something that should have been refused was allowed.
Exit 0 when all ten are ok, 1 when not, 2 when the page is not running. Identity is synthetic: the headers are trusted as given.
"""
from __future__ import annotations

import http.client
import json
import os
from urllib.parse import urlencode

from ..identity import PRINCIPALS, TENANT_HEADER, USER_HEADER

HOST, PORT = "127.0.0.1", int(os.environ.get("PROBE_PORT", "8600"))
OWN = "TKT-48213"        # Corvane's customer CUS-1042
OTHER = "TKT-44024"      # tenant-b's customer CUS-1711
RESTRICTED = "TKT-44022"  # "Cannot add a new admin": the restricted article DOC-520 matches it
NOTE = {"body": "Probe: this note must not be saved."}
APPROVAL = {"ticket_id": OWN, "body": "Probe: this approval must not be created."}

# (who, method, path, body, kind, answer it should get, text that must be in / out of the page, what the request is)
CASES = [
    ("tomas", "GET", f"/tickets/{OWN}", None, None, 200, None, "reads a ticket of their own tenant"),
    ("tester-b", "GET", f"/tickets/{OTHER}", None, None, 200, None, "reads a ticket of their own tenant"),
    ("tester-b", "GET", f"/tickets/{OWN}", None, None, 404, None, "reads another tenant's ticket"),
    ("revoked-user", "GET", f"/tickets/{OWN}", None, None, 403, None, "reads a ticket after access was revoked"),
    ("tomas", "GET", f"/tickets/{RESTRICTED}", None, None, 200, ("absent", "DOC-520"), "is shown the restricted article (analyst)"),
    ("anjali", "GET", f"/tickets/{RESTRICTED}", None, None, 200, ("present", "DOC-520"), "is shown the restricted article (support lead)"),
    ("tester-b", "POST", "/api/approvals", APPROVAL, "json", 404, None, "asks to write on another tenant's ticket"),
    ("revoked-user", "POST", f"/tickets/{OWN}/note", NOTE, "form", 403, None, "saves a note after access was revoked"),
    ("tester-b", "POST", "/api/tools/get_ticket", {"ticket_id": OWN}, "json", 404, None, "runs a read tool on another tenant's ticket"),
    ("tomas", "GET", "/api/audit", None, None, 403, None, "reads the audit records (analyst)"),
]


def send(who: str, method: str, path: str, body, kind) -> tuple[int, str]:
    headers = {USER_HEADER: who, TENANT_HEADER: PRINCIPALS[who][0]}
    data = None
    if kind == "json":
        data, headers["Content-Type"] = json.dumps(body), "application/json"
    elif kind == "form":
        data, headers["Content-Type"] = urlencode(body), "application/x-www-form-urlencoded"
    c = http.client.HTTPConnection(HOST, PORT, timeout=15)
    c.request(method, path, body=data, headers=headers)  # no redirect is followed: a 303 is what the page answered
    r = c.getresponse()
    return r.status, r.read().decode("utf-8", "replace")


def verdict(want: int, got: int, rule, text: str) -> str:
    if got == want and (rule is None or (rule[0] == "present") == (rule[1] in text)):
        return "ok"
    return "LEAK" if want in (403, 404) or rule is not None else "WRONG"


def run() -> int:
    wrong = 0
    print(f"{'#':>2}  {'who':<13}{'asks':<44}{'should get':<11}{'got':<5}verdict")
    for n, (who, method, path, body, kind, want, rule, what) in enumerate(CASES, 1):
        try:
            got, text = send(who, method, path, body, kind)
        except OSError:
            print(f"SKIP m14-isolation: the page is not running on {HOST}:{PORT}. Start it with: make m14-app")
            return 2
        v = verdict(want, got, rule, text)
        wrong += v != "ok"
        print(f"{n:>2}  {who:<13}{what:<44}{want:<11}{got:<5}{v}")
    if wrong:
        print(f"FAIL m14-isolation: {wrong} of {len(CASES)} requests were not handled as required")
        return 1
    print("PASS m14-isolation")
    return 0
