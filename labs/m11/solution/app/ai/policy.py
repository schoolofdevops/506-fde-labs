"""The rules that decide before a model is asked, and that a model cannot overrule.

1. When sources on the same topic disagree, one of them governs. The stronger authority wins: a policy over a
   runbook, a runbook over a past resolution. Between two of the same authority, the newer effective date wins.
2. A model is asked only when there is something to answer from: at least one document or past resolution in use.
"""
from __future__ import annotations

from dataclasses import dataclass, field

AUTHORITY_ORDER = {"policy": 0, "runbook": 1, "past_resolution": 2}  # strongest first
MIN_CONFIDENCE = 0.7  # below this a person decides, whatever the model suggests


@dataclass
class Ruling:
    in_use: list[dict] = field(default_factory=list)      # the items a draft may rely on, in page order
    set_aside: list[dict] = field(default_factory=list)   # one entry per item not used: {"item", "winner", "why"}


def governing(items: list[dict]) -> Ruling:
    """Split the evidence items into the ones in use and the ones set aside.

    Items with no topic (the ticket, the plan) are always in use. Items that share a topic are compared: the
    strongest authority governs, and between equals the newest effective date. The others are set aside, each with
    the item that won and the reason ("authority" or "date").
    """
    winners: dict[str, dict] = {}
    for item in items:
        topic = item["topic"]
        if topic is None:
            continue
        best = winners.get(topic)
        if best is None or _rank(item) < _rank(best):
            winners[topic] = item
    ruling = Ruling()
    for item in items:
        winner = winners.get(item["topic"])
        if winner is None or winner is item:
            ruling.in_use.append(item)
        else:
            why = "authority" if item["authority"] != winner["authority"] else "date"
            ruling.set_aside.append({"item": item, "winner": winner, "why": why})
    return ruling


def _rank(item: dict) -> tuple:
    """Smaller is stronger. ISO dates sort as text, so the newest date gets the smallest key by negating its digits."""
    return (AUTHORITY_ORDER[item["authority"]], -int(item["effective_date"].replace("-", "")), item["id"])


def enough_evidence(in_use: list[dict]) -> bool:
    """True when a draft would have something to stand on: a document or a past resolution, not only system records."""
    return any(item["authority"] for item in in_use)
