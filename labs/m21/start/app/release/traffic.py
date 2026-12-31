"""Open ticket pages the way a person does, and say what each person was shown. Plain HTTP to the page on port 8600.

Identity is synthetic: the request carries the two lab headers and the page trusts them as given (module 14).
"""
from __future__ import annotations

import http.client
import os
import time

from ..identity import PRINCIPALS, TENANT_HEADER, USER_HEADER

HOST, PORT = "127.0.0.1", int(os.environ.get("PROBE_PORT", "8600"))


def describe(html: str) -> tuple[bool, bool]:
    """(the evidence panel is on the page, the assist is on the page)."""
    return "<h2>Evidence</h2>" in html, 'id="assist"' in html


def fetch(user: str, ticket_id: str, correlation_id: str = "") -> tuple[int, str]:
    """Status and body of the ticket page as `user`. Status 0 when the page is not running."""
    headers = {USER_HEADER: user, TENANT_HEADER: PRINCIPALS[user][0]}
    if correlation_id:
        headers["X-Correlation-ID"] = correlation_id
    try:
        c = http.client.HTTPConnection(HOST, PORT, timeout=60)
        c.request("GET", f"/tickets/{ticket_id}", headers=headers)
        r = c.getresponse()
        return r.status, r.read().decode("utf-8", "replace")
    except OSError:
        return 0, ""


def shown(ticket_id: str, user: str, correlation_id: str = "") -> tuple[int, bool, bool]:
    status, html = fetch(user, ticket_id, correlation_id)
    evidence, assist = describe(html)
    return status, evidence, assist


def wait_for_runs(count, expected: int, seconds: float = 15.0) -> int:
    """Poll `count()` until it reaches `expected` or the time is up: a shadow run is stored after the page is sent."""
    deadline = time.monotonic() + seconds
    while True:
        n = count()
        if n >= expected or time.monotonic() >= deadline:
            return n
        time.sleep(0.25)
