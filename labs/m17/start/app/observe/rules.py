"""The two rules behind the measures and the alert. Pure functions: no database, no clock and no page, so they can be tested with
nothing running.

freshness   is a stored copy of a ticket still fresh, or stale? The time `now` is an argument, so a test (and the report's
            --hours-later) can say what the answer will be later without waiting.
alert_for   given the measures, is there something an operator must decide, and what does the message say?

The limits are written down here, as numbers, before anything goes wrong. A value exactly at a limit is not over it.
"""
from __future__ import annotations

from datetime import datetime, timedelta

STALE_AFTER_MINUTES = 60     # a synced copy older than this is stale
STALE_SHARE_MAX_PCT = 10     # alert when more than this share of the synced tickets is stale
AVAILABILITY_MIN_PCT = 99    # alert when fewer than this share of the requests got an answer without a server error
P95_LIMIT_MS = 2500          # alert when the p95 page time is over this
MIN_REQUESTS = 5             # fewer requests than this are too few to judge availability or latency

# What the operator is asked to decide, and who decides. The message is built from this table, so the wording is reviewed once.
# The "if_ignored" text is printed after the label "if nobody decides", so it starts with a lowercase letter, as the decision text does after "Decide: ".
DECISIONS = {
    "availability": {
        "decide": "Decide: keep the assist on while the cause is found, or switch generation off so analysts work from the evidence panel?",
        "if_ignored": "analysts keep meeting error pages during their shift.",
        "owner": "kenji"},
    "stale-data": {
        "decide": "Decide: run the connector sync now, or tell analysts to check the ticketing system by hand until it has run?",
        "if_ignored": "the evidence panel and the drafts can show a ticket's old status as if it were current.",
        "owner": "kenji"},
    "latency": {
        "decide": "Decide: switch generation off until the model endpoint recovers, or keep it on and accept slow pages?",
        "if_ignored": "analysts wait on every page that needs the model, and some stop opening the page.",
        "owner": "anjali"},
}


def alert(name: str, fact: str) -> dict:
    """The alert for `name` with what is true now. The decision, the owner and what happens if nobody decides come from DECISIONS."""
    return {"name": name, "fact": fact, **DECISIONS[name]}


def freshness(synced_at: datetime, now: datetime, limit_minutes: int = STALE_AFTER_MINUTES) -> str:
    """"stale" when the copy is older than the limit, otherwise "fresh". Exactly at the limit is fresh. A copy stamped in the future
    (a clock that is a little off) is fresh."""
    return "stale" if now - synced_at > timedelta(minutes=limit_minutes) else "fresh"


def alert_for(m: dict) -> dict | None:
    """None while nothing needs a decision, otherwise the one alert to send, the most urgent first.

    `m` has: requests, errors (requests with a server error), p95_ms, stale (tickets), synced (tickets).

    1. availability: needs MIN_REQUESTS requests. Over the limit when errors are more than (100 - AVAILABILITY_MIN_PCT) percent.
    2. stale-data: needs at least one synced ticket (no request count). Over the limit when stale tickets are more than
       STALE_SHARE_MAX_PCT percent of the synced tickets.
    3. latency: needs MIN_REQUESTS requests. Over the limit when p95_ms is more than P95_LIMIT_MS.

    The fact is one sentence with the numbers (the counts and the limit). Use whole-number arithmetic, never a float comparison.
    """
    requests, errors = m["requests"], m["errors"]
    if requests >= MIN_REQUESTS and errors * 100 > requests * (100 - AVAILABILITY_MIN_PCT):
        return alert("availability", f"{errors} of {requests} requests ended in a server error, below the availability floor of {AVAILABILITY_MIN_PCT}%")
    if m["synced"] > 0 and m["stale"] * 100 > m["synced"] * STALE_SHARE_MAX_PCT:
        return alert("stale-data", f"{m['stale']} of {m['synced']} synced tickets are older than {STALE_AFTER_MINUTES} minutes, "
                                   f"over the limit of {STALE_SHARE_MAX_PCT}%")
    if requests >= MIN_REQUESTS and m["p95_ms"] > P95_LIMIT_MS:
        return alert("latency", f"the p95 page time is {m['p95_ms']} ms over {requests} requests, over the limit of {P95_LIMIT_MS} ms")
    return None
