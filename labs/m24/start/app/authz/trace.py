"""A trace of one request that a security reviewer can read (optional section).

The application log holds one JSON line per event, and some lines carry more than a reviewer needs: a note's text, a header, a
setting. A sanitized trace keeps a short list of named fields and drops everything else, so a new field added to a log line next
month is left out until someone decides it belongs here (an allow-list, not a block-list).
"""
from __future__ import annotations

import json

KEEP = ("ts", "service", "event", "correlation_id", "method", "path", "status", "duration_ms", "actor", "tenant",
        "task", "source", "tool", "action", "decision", "reason", "ticket_id", "approval_id", "note_id")


def sanitize(line: dict) -> dict:
    """The line with only the fields in KEEP."""
    return {k: line[k] for k in KEEP if k in line}


def for_request(text: str, correlation_id: str) -> list[dict]:
    """The sanitized lines of one request, in the order they were written. Lines that are not JSON are ignored."""
    found = []
    for raw in text.splitlines():
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if isinstance(line, dict) and line.get("correlation_id") == correlation_id:
            found.append(sanitize(line))
    return found
