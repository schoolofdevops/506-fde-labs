"""The two release rules. Pure functions: no database, no request and no model, so they can be tested with nothing running.

A new version of the assistant is let out in steps. These two rules decide who is shown it and when to take it back. Both are
written down before the release, as numbers and names, so nobody has to argue about them while something is going wrong.
The stage switch, the page and the `watch` command all ask these functions; none of them has its own copy of the rule.
"""
from __future__ import annotations

from ..evals.report import percentile

STAGES = ("replay", "shadow", "opt_in", "general")
P95_LIMIT_MS = 2500       # the p95 time of the assist step, in milliseconds, over the last runs
NO_ANSWER_LIMIT = 0.25    # the share of runs the model gave no answer to
MIN_RUNS = 5              # fewer runs than this are too few to judge


def exposure(stage: str, user: str, cohort: frozenset[str]) -> str:
    """What one request does with the new version: "none", "shadow" or "show".

    none    the new version is not run: the person gets the current page (the evidence panel only)
    shadow  it is run after the page is sent and its answer is stored, and nobody is shown it
    show    it is run and its answer is on the page

    replay: none for everyone. shadow: shadow for everyone. opt_in: show for the people in `cohort`, none for the rest.
    general: show for everyone. A stage nobody defined: none, so a typing mistake never exposes anyone.
    """
    if stage == "shadow":
        return "shadow"
    if stage == "general":
        return "show"
    if stage == "opt_in" and user in cohort:
        return "show"
    return "none"


def rollback_reason(runs: list[dict]) -> str | None:
    """None while the new version is healthy, otherwise one sentence that says why to go back.

    `runs` are the most recent runs of the assist step, oldest first. Each is a dict with `elapsed_ms` (how long the step took),
    `decision` (draft, escalate or None) and `reason` (the word "unavailable" when the model gave no answer).

    1. Fewer than MIN_RUNS runs: None, there is too little to judge.
    2. The p95 of `elapsed_ms` (percentile(values, 95)) is over P95_LIMIT_MS: a sentence with "p95", the time and the limit.
    3. The share of runs whose `reason` is "unavailable" is over NO_ANSWER_LIMIT: a sentence with "no answer", the counts and the limit.
    A value exactly at a limit is not over it.
    """
    if len(runs) < MIN_RUNS:
        return None
    p95 = percentile([r["elapsed_ms"] for r in runs], 95)
    if p95 > P95_LIMIT_MS:
        return f"the p95 time of the assist step is {p95} ms, over the limit of {P95_LIMIT_MS} ms"
    silent = sum(1 for r in runs if r["reason"] == "unavailable")
    if silent / len(runs) > NO_ANSWER_LIMIT:
        return f"{silent} of {len(runs)} runs got no answer from the model, over the limit of {round(NO_ANSWER_LIMIT * 100)}%"
    return None
