"""What was recorded and what the practice weeks hold, printed beside the assumptions. Pure functions over counts and rows: no database, no page.

Two sources, never mixed up on the screen. The observation is recorded: three analysts, 21 sessions, the application's own release log and
usage events (module 18, read through the funnel of module 19). The practice weeks are seeded practice data made for the course (module 19), not
Corvane's cases. An attempt is a draft an analyst acted on: accepted (sent as it was or with edits) or rejected.
"""
from __future__ import annotations

from fractions import Fraction

from ..metrics.rates import describe
from ..metrics.report import FIRST_PILOT_WEEK, table, tenths
from .money import count, inr, money

OBSERVATION = "recorded (observation)"
PRACTICE = "practice data (seeded)"


def practice_figures(rows: list[dict]) -> dict:
    """The pilot weeks of the practice file, eligible cases only: cases, attempts, accepted, rejected, and reopens of finished cases shown a draft."""
    pool = [r for r in rows if r["week"] >= FIRST_PILOT_WEEK and r["eligible"]]
    shown_done = [r for r in pool if r["exposed"] and r["completed"]]
    accepted = sum(r["as_is"] + r["edited"] for r in pool)
    rejected = sum(r["rejected"] for r in pool)
    return {"first_week": FIRST_PILOT_WEEK, "last_week": max(r["week"] for r in rows) if rows else 0, "cases": len(pool), "attempts": accepted + rejected,
            "accepted": accepted, "rejected": rejected, "finished_shown": len(shown_done), "reopened_shown": sum(r["reopened"] for r in shown_done)}


def observation_figures(f: dict, calls: int) -> dict:
    """The funnel counts of module 19 as the model reads them, plus the model calls of the shown runs."""
    accepted = f["as_is"] + f["with_edits"]
    return {"opened": f["opened"], "shown": f["served"], "eligible": f["eligible"], "attempts": accepted + f["rejected"], "accepted": accepted,
            "rejected": f["rejected"], "units": f["units"], "calls": calls}


def safe(n: int, d: int) -> str:
    """describe, except that a count that does not add up is said in words instead of stopping the report."""
    try:
        return describe(n, d)
    except ValueError:
        return f"{n} of {d} (does not add up: to count again, uv run python -m app.adoption migrate, then uv run python -m app.metrics load)"


def render_recorded(measured: dict | None, cost_per_attempt: Fraction) -> str:
    """The table of recorded and practice figures, the spend lines and the price your cost per attempt implies."""
    if measured is None or measured.get("observation") is None or measured.get("practice") is None:
        return ("Recorded figures: not shown, because nothing is loaded. Load them with: uv run python -m app.metrics load\n"
                "Without them every assumption below stands alone, with nothing to compare it with.")
    o, p = measured["observation"], measured["practice"]
    weeks = f"weeks {p['first_week']} to {p['last_week']}"
    rows = [
        ["attempts (drafts acted on), of eligible cases", OBSERVATION, safe(o["attempts"], o["eligible"])],
        ["attempts (drafts acted on), of eligible cases", PRACTICE, f"{safe(p['attempts'], p['cases'])}, {weeks}"],
        ["accepted, of attempts", OBSERVATION, safe(o["accepted"], o["attempts"])],
        ["accepted, of attempts", PRACTICE, safe(p["accepted"], p["attempts"])],
        ["reopened, of finished cases shown a draft", PRACTICE, safe(p["reopened_shown"], p["finished_shown"])],
        ["reopened, of finished cases", OBSERVATION, "not recorded: the observation ends when the reply is sent"],
        ["model calls, per shown run", OBSERVATION, f"{count(o['calls'])} calls in {count(o['shown'])} shown runs ({tenths(o['calls'], o['shown'])} per run)"],
        ["spend units, per attempt", OBSERVATION, f"{count(o['units'])} units over {count(o['attempts'])} attempts ({tenths(o['units'], o['attempts'])} per attempt)"],
    ]
    out = ["Beside your assumptions: what was recorded, and what the practice weeks hold", "", table(["measure", "source", "result"], rows), "",
           "The observation is three analysts and a few tickets, so a rate out of fewer than 10 cases prints no percentage. The practice weeks are seeded practice data "
           "made for this course, not Corvane's cases. A spend unit is a token in or out as the model endpoint counted it, not money."]
    if o["attempts"] > 0 and o["units"] > 0:
        price = money(cost_per_attempt * 1000 * o["attempts"] / o["units"])
        out.append(f"Your expected cost per attempt of {inr(money(cost_per_attempt))} INR is {inr(price)} INR per 1,000 of those spend units "
                   f"({count(o['attempts'])} attempts, a rough size). Take the real price from the supplier's quote.")
    return "\n".join(out)
