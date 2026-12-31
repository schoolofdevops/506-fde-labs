"""Checks on what a model sends back. Nothing a model returns reaches the page before it passes here.

A model returns text. We asked for JSON with fixed fields, but asking is not a guarantee: the text can be something
else, a field can be missing, a value can be outside the list we gave, and a draft can cite a source that is not on
the page. Each check raises OutputInvalid with a sentence a person can read.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from .adapter import CATEGORIES

DECISIONS = ("draft", "escalate")
MARKER = re.compile(r"\[(ev-[a-z]+-\d+)\]")  # a citation inside the text of a draft, such as [ev-documents-1]


class OutputInvalid(Exception):
    """The model's answer cannot be used. The message says why, in words for the analyst."""


@dataclass(frozen=True)
class Classification:
    category: str
    confidence: float
    decision: str
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class Draft:
    body: str
    citations: tuple[str, ...]


def _object(text: str) -> dict:
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        raise OutputInvalid("the answer is not JSON")
    if not isinstance(data, dict):
        raise OutputInvalid("the answer is not a JSON object")
    return data


def parse_classification(text: str, known_ids: set[str]) -> Classification:
    """Turn the model's text into a Classification, or raise OutputInvalid. `known_ids` are the evidence ids it was given."""
    data = _object(text)
    missing = [k for k in ("category", "confidence", "decision", "evidence") if k not in data]
    if missing:
        raise OutputInvalid("the answer has no " + ", ".join(missing))
    if data["category"] not in CATEGORIES:
        raise OutputInvalid(f"category {data['category']} is not one of the six we use")
    confidence = data["confidence"]
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise OutputInvalid(f"confidence {confidence} is not a number from 0 to 1")
    if data["decision"] not in DECISIONS:
        raise OutputInvalid(f"decision {data['decision']} is not draft or escalate")
    evidence = data["evidence"]
    if not isinstance(evidence, list) or not all(isinstance(e, str) for e in evidence):
        raise OutputInvalid("evidence is not a list of ids")
    unknown = [e for e in evidence if e not in known_ids]
    if unknown:
        raise OutputInvalid("it relies on " + ", ".join(unknown) + ", which is not on this page")
    return Classification(data["category"], float(confidence), data["decision"], tuple(evidence))


def parse_draft(text: str, known_ids: set[str]) -> Draft:
    """Turn the model's text into a Draft, or raise OutputInvalid. A draft must cite, and only what is on the page."""
    data = _object(text)
    body, citations = data.get("body"), data.get("citations")
    if not isinstance(body, str) or not body.strip():
        raise OutputInvalid("the draft has no text")
    if not isinstance(citations, list) or not all(isinstance(c, str) for c in citations):
        raise OutputInvalid("citations is not a list of ids")
    if not citations:
        raise OutputInvalid("the draft cites no source")
    cited = list(dict.fromkeys(citations + MARKER.findall(body)))  # the list plus every [ev-...] marker in the text
    unknown = [c for c in cited if c not in known_ids]
    if unknown:
        raise OutputInvalid("the draft cites " + ", ".join(unknown) + ", which is not on this page")
    return Draft(body.strip(), tuple(citations))
