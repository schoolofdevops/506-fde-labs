"""Shadow mode: run the new version beside the current page, store what it said, show nobody.

run_shadow() is added to the response as a background task, so it starts after the page has been sent. It must never be able to
slow the page, change it or fail it: whatever goes wrong inside it is written to the log and dropped.

lines() and summary() are the comparison: for every ticket, what the current page showed, what the new version would have done,
and how that grades against the labelled case of module 12 (the same grading rule).
"""
from __future__ import annotations

import time

from ..ai import assist, switches
from ..evals import report
from ..evals.cases import Case
from ..evals.grade import grade
from ..evals.systems import Outcome
from . import state

CURRENT = "evidence panel only"


def run_shadow(app, found, user: str, correlation_id: str, stage: str) -> None:
    """Run the assist step for a ticket the page has already been sent for, and store the run. Never raises."""
    try:
        if found is None or found.ticket is None:
            return
        conn = app.state.connect()
        try:
            started = time.perf_counter()
            a = assist.run(found.ticket, found.items, app.state.model, switches.read(conn, app.state.cfg), correlation_id)
            elapsed = round((time.perf_counter() - started) * 1000)
            state.record_run(conn, mode="shadow", stage=stage, ticket_id=found.ticket["ticket_id"], actor=user,
                             correlation_id=correlation_id, elapsed_ms=elapsed, **state.run_fields(a))
        finally:
            conn.close()
    except Exception as e:  # noqa: BLE001 - nothing that happens in a shadow run may reach the person using the page
        app.state.log.write("shadow_failed", correlation_id=correlation_id, error=type(e).__name__)


def outcome_of(row: dict) -> Outcome:
    return Outcome(row["decision"], tuple(row["cited"]), tuple(row["given"]), row["calls"], row["latency_ms"], row["cost_units"], row["reason"])


def lines(rows: list[dict], cases: list[Case]) -> list[dict]:
    """One line per ticket, from its newest run, in ticket order."""
    newest: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: r["n"]):
        newest[r["ticket_id"]] = r
    by_ticket = {c.ticket_id: c for c in cases}
    out = []
    for ticket in sorted(newest):
        r = newest[ticket]
        o = outcome_of(r)
        case = by_ticket.get(ticket)
        v = grade(case, o) if case else None
        out.append({"ticket": ticket, "current": CURRENT, "decision": r["decision"], "action": o.action,
                    "label": case.expected_decision if case else "-", "verdict": v.result if v else "-",
                    "why": v.reason if v else "", "elapsed_ms": r["elapsed_ms"], "reason": r["reason"]})
    return out


def summary(rows: list[dict], shown: list[dict]) -> dict:
    count = lambda word: sum(1 for l in shown if l["verdict"] == word)  # noqa: E731
    return {"runs": len(shown), "pass": count("pass"), "fail": count("fail"), "abstain": count("abstain"),
            "no_answer": sum(1 for l in shown if l["reason"] == "unavailable"),
            "p95_ms": report.percentile([l["elapsed_ms"] for l in shown], 95)}
