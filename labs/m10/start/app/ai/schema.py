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
    data = json.loads(text)  # TODO (Part A): this trusts whatever the model sent. Check every field first.
    return Classification(data["category"], data["confidence"], data["decision"], tuple(data.get("evidence", [])))


def parse_draft(text: str, known_ids: set[str]) -> Draft:
    """Turn the model's text into a Draft, or raise OutputInvalid. A draft must cite, and only what is on the page."""
    data = json.loads(text)  # TODO (Part A): this accepts any citation, even one that is not on the page.
    return Draft(data["body"], tuple(data.get("citations", [])))
