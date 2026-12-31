"""The privacy check: nothing secret and no ticket text may be in a span or a log. Pure: the caller reads the files and the database.

Three things are looked for. A span attribute whose name is not on the allowed list (tracing.ALLOWED). The value of a secret (the
ticketing token, the model key) anywhere in a file. A ticket's subject anywhere in a file. A line that says `Bearer ` is also a failure:
that is how a header value would look. A problem names what was found and where, never the value.
"""
from __future__ import annotations

import json

from .tracing import ALLOWED

MIN_LENGTH = 6   # a shorter secret would match ordinary words
MIN_TEXT = 12    # a shorter ticket subject would match ordinary words in a log


def scan(span_text: str, logs: dict[str, str], secrets: dict[str, str], ticket_texts: list[str]) -> list[str]:
    problems: list[str] = []
    for n, line in enumerate(span_text.splitlines(), 1):
        try:
            attrs = json.loads(line).get("attrs", {})
        except ValueError:
            problems.append(f"the span file has a line that is not JSON (line {n})")
            continue
        for name in attrs:
            if name not in ALLOWED:
                problems.append(f"the span on line {n} has the attribute {name}, which is not on the allowed list")
    files = {"the span file": span_text, **logs}
    for where, text in files.items():
        for label, value in secrets.items():
            if len(value) >= MIN_LENGTH and value in text:
                problems.append(f"{label} appears in {where}")
        if "Bearer " in text:
            problems.append(f"a header value (Bearer) appears in {where}")
        for subject in ticket_texts:
            if len(subject) >= MIN_TEXT and subject in text:
                problems.append(f"ticket text appears in {where}")
                break
    return problems
