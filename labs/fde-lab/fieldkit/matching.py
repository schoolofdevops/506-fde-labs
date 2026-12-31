"""The interview-card matching rule (locked in the m1 seam).

A trigger is a string of words. A space means AND, a `|` inside a word means OR.
    "late|delay carrier"  matches a question that has (late or delay) and carrier.
Word order does not matter. Case does not matter. A few plain suffixes are ignored
(plural s, ed, ing) so "approves" and "approved" both match the trigger "approve".
"""
from __future__ import annotations

import re

_WORD = re.compile(r"[a-z0-9]+")


def stem(word: str) -> str:
    w = word.lower()
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("ing") and len(w) > 5:
        w = w[:-3]
    elif w.endswith("ed") and len(w) > 4:
        w = w[:-2]
    elif w.endswith(("ses", "xes", "ches", "shes")) and len(w) > 4:
        w = w[:-2]
    elif w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        w = w[:-1]
    if w.endswith("e") and len(w) > 3:
        w = w[:-1]
    return w


def normalise(text: str) -> set[str]:
    return {stem(w) for w in _WORD.findall(text.lower())}


def matches(trigger: str, question_words: set[str]) -> bool:
    parts = trigger.split()
    if not parts:
        return False
    return all(any(stem(alt) in question_words for alt in part.split("|") if alt) for part in parts)
