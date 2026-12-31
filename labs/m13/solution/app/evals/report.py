"""Counts, latency, cost and the comparison of two systems on the same cases."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .cases import Case
from .grade import Verdict
from .systems import Outcome


@dataclass(frozen=True)
class Scored:
    case: Case
    outcome: Outcome
    verdict: Verdict


def percentile(values: list[int], p: int) -> int:
    """The nearest-rank percentile: sort the values, take the one at rank ceil(p / 100 * n). No values give 0."""
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[math.ceil(p / 100 * len(ordered)) - 1]


def cost_per_accepted_task(rows: list[Scored]) -> int | None:
    """All the cost units spent on these cases, passed or not, divided by the cases that passed (rounded).
    None when nothing passed."""
    accepted = sum(1 for r in rows if r.verdict.result == "pass")
    if accepted == 0:
        return None
    return round(sum(r.outcome.cost_units for r in rows) / accepted)


def block(rows: list[Scored]) -> dict:
    count = lambda result: sum(1 for r in rows if r.verdict.result == result)  # noqa: E731
    answered = [r.outcome.latency_ms for r in rows if r.outcome.latency_ms]  # latency is the model's: cases it never answered are left out
    return {"n": len(rows), "pass": count("pass"), "fail": count("fail"), "abstain": count("abstain"),
            "latency_ms_p50": percentile(answered, 50), "latency_ms_p95": percentile(answered, 95),
            "cost_per_accepted_task": cost_per_accepted_task(rows)}


def summarize(rows: list[Scored]) -> dict:
    """The evaluation report: one block per category and one for all cases."""
    cats = sorted({r.case.category for r in rows})
    return {"categories": {c: block([r for r in rows if r.case.category == c]) for c in cats}, "all": block(rows)}


def compare(baseline: list[Scored], candidate: list[Scored]) -> dict:
    """The same cases under both systems: what got better, what got worse, where neither gave an answer."""
    base = {r.case.case_id: r for r in baseline}
    better, worse, neither = [], [], []
    for r in candidate:
        b = base[r.case.case_id]
        if b.verdict.result != "pass" and r.verdict.result == "pass":
            better.append((r.case.case_id, b.verdict.result))
        elif b.verdict.result == "pass" and r.verdict.result != "pass":
            worse.append((r.case.case_id, r.verdict.result))
        elif b.outcome.decision is None and r.verdict.result == "abstain":
            neither.append((r.case.case_id, ""))
    return {"better": better, "worse": worse, "neither": neither}
