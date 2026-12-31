"""The two rules behind the response to a stale-copy incident. Pure functions: no database, no clock and no page, so they can be
tested with nothing running.

may_draft         may the page offer a draft from a saved copy this old? The limit is the same 60 minutes the stale-data alert uses.
affected_tickets  which tickets were shown a draft built from a copy older than the limit, read from the span file?

A copy exactly at the limit is fresh, as in observe.rules.freshness.
"""
from __future__ import annotations

from ..observe.rules import STALE_AFTER_MINUTES


def may_draft(copy_age_minutes: int | None, limit_minutes: int = STALE_AFTER_MINUTES) -> bool:
    """False when the copy is older than the limit, or when its age is not known. True otherwise (exactly at the limit is fine)."""
    return copy_age_minutes is not None and copy_age_minutes <= limit_minutes


def affected_tickets(spans: list[dict], limit_minutes: int = STALE_AFTER_MINUTES) -> list[str]:
    """The ticket ids, each once, in the order they were first shown a draft from a copy older than the limit.

    `spans` are the records in var/traces.jsonl. The page writes one span named "assist" for every ticket it assisted. Its attrs hold
    "fde.ticket_id", "fde.copy_age_minutes" (whole minutes) and "fde.ai.decision" ("draft" when a draft was offered). A page that
    refused a draft has the decision "none", so that ticket is not affected. Spans with any other name are not assist runs.
    """
    found: list[str] = []
    for s in spans:
        a = s["attrs"]
        if s["name"] == "assist" and a.get("fde.ai.decision") == "draft" and a.get("fde.copy_age_minutes", 0) > limit_minutes:
            if a["fde.ticket_id"] not in found:
                found.append(a["fde.ticket_id"])
    return found
