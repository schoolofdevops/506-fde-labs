"""The small helpers the rules of module 25 share. Pure: text in, answers out.

The rules are data (packs/purchasing/docs/interview.rules.json). Every rule returns a `Result` that says what is missing and never writes the answer.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from ..practical import accept, data

SINGLE = re.compile(r"^[a-z]$")


@dataclass(frozen=True)
class Result:
    id: str
    ok: bool
    why: str


def load() -> dict:
    return json.loads((data.PACK / "docs" / "interview.rules.json").read_text(encoding="utf-8"))


def words(text: str) -> int:
    return len(re.findall(r"\w+", text))


def sections(text: str) -> dict[str, str]:
    """Each `##` heading (lower case) with the text under it; comments removed."""
    return accept.sections(text)


def section(text: str, label: str) -> str:
    return sections(text).get(label.lower(), "")


def has_any(text: str, needles) -> bool:
    """True when the text holds one of the phrases, ignoring case. A single letter must stand alone: the letter y in "yes" is not the value Y."""
    low = text.lower()
    for n in needles:
        n = n.lower()
        if SINGLE.match(n):
            if re.search(rf"(?<![a-z0-9]){n}(?![a-z0-9])", low):
                return True
        elif n in low:
            return True
    return False


def has_word_start(text: str, stems) -> bool:
    """True when a word of the text starts with one of the stems: `own` finds owner and owns, and never known."""
    low = text.lower()
    return any(re.search(rf"\b{re.escape(s.lower())}", low) for s in stems)


def line_value(body: str, label: str) -> str:
    """The text after `Label:` on a line of a section, or an empty string."""
    m = re.search(rf"^\s*(?:[-*]\s*)?(?:\*\*)?{re.escape(label)}(?:\*\*)?\s*:\s*(.*?)\s*$", body, re.I | re.M)
    return m.group(1).strip() if m else ""


def whole_numbers(text: str) -> list[int]:
    """Every whole number written in the text, as a list."""
    return [int(t.replace(",", "")) for t in re.findall(r"\d[\d,]*\d|\d", text)]
