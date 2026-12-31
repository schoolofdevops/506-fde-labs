"""The business case for one month of the assist, as pure functions over an assumptions file. No database, no page and no clock.

Everything is worked out from exact fractions (the file is read with `Decimal`, never a binary float), whole tickets are rounded half up and
every printed amount is rounded half up to two decimals once. The cost per successful task is divided by `rules.cost_per_accepted`, the
function written in the lab. All money is in Indian rupees (INR), and every figure is synthetic.
"""
from __future__ import annotations

import tomllib
from decimal import Decimal
from fractions import Fraction
from math import ceil

from ..metrics.report import table
from .money import count, exact, inr, money, plain, tenths_up, whole
from .rules import MIN_ACCEPTED, cost_per_accepted

SCENARIOS = ("low", "expected", "high")
SHARED = ("tickets_per_month", "eligible_per_month", "fixed_monthly_cost")
PER_SCENARIO = ("adoption", "acceptance", "minutes_saved", "minutes_lost", "hourly_rate", "cost_per_attempt", "reopen_rate", "rework_minutes", "cash_share")
PERCENT = ("adoption", "acceptance", "reopen_rate", "cash_share")
VERDICTS = ("renew", "redesign", "expand", "stop")

LABELS = {
    "eligible_per_month": ("eligible tickets a month", "tickets"),
    "adoption": ("adoption", "% of eligible tickets where a draft is acted on"),
    "acceptance": ("acceptance", "% of those attempts that are accepted"),
    "minutes_saved": ("minutes saved per accepted draft", "minutes, after review"),
    "minutes_lost": ("minutes added per rejected attempt", "minutes"),
    "hourly_rate": ("analyst cost per hour", "INR"),
    "cost_per_attempt": ("cost per attempt", "INR"),
    "fixed_monthly_cost": ("fixed monthly cost", "INR, used or not"),
    "reopen_rate": ("reopen rate", "% of accepted drafts that come back"),
    "rework_minutes": ("minutes of rework per reopen", "minutes"),
    "cash_share": ("cash share", "% of the value of released hours turned into money"),
}

# What the figures leave out. Printed on every run; the word before the colon is what a document can point at.
NOT_COUNTED = (
    ("implementation", "building and connecting the assist, and training the team"),
    ("use of hours", "what the released hours are used for: they are capacity, and money only where the customer turns them into money"),
    ("customers", "any effect on the customers' experience or on their reopens beyond the rate in the file"),
    ("price", "a change in the price per attempt or in the fixed cost after renewal"),
    ("reopens", "rework from reopened drafts, unless the reopen rate in the file is above 0"),
)


class AssumptionError(ValueError):
    """The assumptions file cannot be used. The message says which table and which name."""


def parse(text: str) -> dict:
    """The assumptions file as exact fractions: {"shared": {...}, "low": {...}, "expected": {...}, "high": {...}}."""
    try:
        data = tomllib.loads(text, parse_float=Decimal)
    except tomllib.TOMLDecodeError as e:
        raise AssumptionError(f"the file is not valid TOML: {e}") from None
    out: dict[str, dict[str, Fraction]] = {}
    for table_name, names in (("shared", SHARED),) + tuple((s, PER_SCENARIO) for s in SCENARIOS):
        t = data.get(table_name)
        if not isinstance(t, dict):
            raise AssumptionError(f"the table [{table_name}] is missing")
        unknown = [k for k in t if k not in names]
        if unknown:
            raise AssumptionError(f"[{table_name}] has `{unknown[0]}`, which is not an assumption of this model (check the spelling)")
        out[table_name] = {}
        for name in names:
            if name not in t:
                raise AssumptionError(f"[{table_name}] has no `{name}`")
            v = t[name]
            if isinstance(v, bool) or not isinstance(v, (int, Decimal)):
                raise AssumptionError(f"[{table_name}] `{name}` must be a number, not {v!r}")
            if v < 0:
                raise AssumptionError(f"[{table_name}] `{name}` cannot be negative ({v})")
            if name in PERCENT and v > 100:
                raise AssumptionError(f"[{table_name}] `{name}` is a percentage and cannot be more than 100 ({v})")
            out[table_name][name] = exact(v)
    if out["shared"]["eligible_per_month"] > out["shared"]["tickets_per_month"]:
        raise AssumptionError("[shared] `eligible_per_month` cannot be more than `tickets_per_month`")
    return out


# --- one month ----------------------------------------------------------------------------------------------

def month(shared: dict, s: dict) -> dict:
    """One month with every input of `s`: counts, hours, money, the cost per successful task and the cash view."""
    eligible = whole(shared["eligible_per_month"])
    attempts = whole(eligible * s["adoption"] / 100)
    accepted = whole(attempts * s["acceptance"] / 100)
    rejected = attempts - accepted
    reopened = whole(accepted * s["reopen_rate"] / 100)
    successful = accepted - reopened
    added, rework = rejected * s["minutes_lost"], reopened * s["rework_minutes"]
    net_minutes = accepted * s["minutes_saved"] - added - rework
    per_minute = s["hourly_rate"] / 60
    value = money(net_minutes * per_minute)
    charges, fixed = money(attempts * s["cost_per_attempt"]), money(shared["fixed_monthly_cost"])
    recurring = charges + fixed
    waste = money((added + rework) * per_minute)
    cash = money(exact(value) * s["cash_share"] / 100) if value > 0 else Decimal("0.00")
    try:
        per_task, why = cost_per_accepted(recurring + waste, successful), None
    except ValueError as e:
        per_task, why = None, str(e)
    return {"eligible": eligible, "attempts": attempts, "accepted": accepted, "rejected": rejected, "reopened": reopened, "successful": successful,
            "hours": money(net_minutes / 60), "value": value, "charges": charges, "fixed": fixed, "recurring": recurring, "net": value - recurring,
            "waste": waste, "per_task": per_task, "per_task_why": why, "cash": cash, "cash_result": cash - recurring}


# --- break-even ---------------------------------------------------------------------------------------------

def value_per_attempt(s: dict) -> Fraction:
    """What one attempt is worth in analyst time, less its own charge (before the fixed monthly cost)."""
    a, r = s["acceptance"] / 100, s["reopen_rate"] / 100
    minutes = a * s["minutes_saved"] - (1 - a) * s["minutes_lost"] - a * r * s["rework_minutes"]
    return minutes * s["hourly_rate"] / 60 - s["cost_per_attempt"]


def attempts_to_break_even(fixed: Fraction, per_attempt: Fraction) -> int | None:
    """The least whole number of attempts whose value covers the fixed monthly cost; None when one attempt does not pay for itself.

    The quotient is exact: with floats, 2450 / (700 * (1 - 0.3)) is 5.000000000000001 and rounds up to 6.
    """
    if per_attempt <= 0:
        return None
    return ceil(fixed / per_attempt)


def break_even(shared: dict, s: dict, m: dict) -> dict:
    """Break-even for the expected case: attempts and adoption, acceptance at the month's attempts, and the cash share. None means not reachable."""
    fixed, eligible = shared["fixed_monthly_cost"], shared["eligible_per_month"]
    needed = attempts_to_break_even(fixed, value_per_attempt(s))
    adoption = None if needed is None or needed > eligible else tenths_up(Fraction(needed) * 100 / eligible)
    acceptance = None
    r, k = s["reopen_rate"] / 100, s["hourly_rate"] / 60
    slope = (s["minutes_saved"] + s["minutes_lost"] - r * s["rework_minutes"]) * k
    if m["attempts"] > 0 and slope > 0:
        need = fixed / m["attempts"] + s["cost_per_attempt"] + s["minutes_lost"] * k
        a = need / slope
        if a <= 1:
            acceptance = tenths_up(max(a, Fraction(0)) * 100)
    cash = None
    if m["value"] > 0:
        c = exact(m["recurring"]) * 100 / exact(m["value"])
        if c <= 100:
            cash = tenths_up(c)
    return {"attempts": needed, "adoption": adoption, "acceptance": acceptance, "cash_share": cash}


# --- the recommendation -------------------------------------------------------------------------------------

def verdict(results: dict) -> tuple[str, str]:
    """What the numbers support, by a rule that is printed with it: (renew | redesign | expand | stop, the reason)."""
    low, expected, high = (results[k] for k in SCENARIOS)
    if expected["net"] <= 0:
        if high["net"] > 0:
            return "redesign", "the expected case does not cover its recurring cost, but the high case does, so a change to adoption, acceptance or cost per attempt could close the gap"
        return "stop", "not even the high case covers its recurring cost"
    if low["net"] <= 0:
        return "renew", "the expected case covers its recurring cost and the low case does not, so renew and do not expand"
    if expected["cash_result"] >= 0:
        return "expand", "all three cases cover their recurring cost and the expected case covers it in cash as well"
    return "renew", "all three cases cover their recurring cost in capacity, but the expected case does not cover it in cash, so expansion waits for a plan that turns hours into money"


RULE = ("rule: the expected case must cover its recurring cost (else redesign if the high case does, else stop); then the low case must too (else renew, "
        "do not expand); then the expected case must cover it in cash (else renew, expand later; if yes, expand)")


# --- the printed result -------------------------------------------------------------------------------------

def assumption_rows(parsed: dict) -> list[list[str]]:
    rows = []
    shared = parsed["shared"]
    rows.append([LABELS["eligible_per_month"][0]] + [plain(shared["eligible_per_month"])] * 3 + [f"tickets, out of {plain(shared['tickets_per_month'])} a month"])
    for name in PER_SCENARIO:
        label, unit = LABELS[name]
        rows.append([label] + [plain(parsed[s][name]) for s in SCENARIOS] + [unit])
    rows.append([LABELS["fixed_monthly_cost"][0]] + [plain(shared["fixed_monthly_cost"])] * 3 + [LABELS["fixed_monthly_cost"][1]])
    return rows


def month_rows(results: dict) -> list[list[str]]:
    def line(label: str, key: str, fmt, how: str) -> list[str]:
        return [label] + [fmt(results[s][key]) for s in SCENARIOS] + [how]

    def per_task(m: dict) -> str:
        return inr(m["per_task"]) if m["per_task"] is not None else f"n/a (under {MIN_ACCEPTED} successful tasks)"

    return [
        line("attempts", "attempts", count, "eligible tickets x adoption"),
        line("accepted drafts", "accepted", count, "attempts x acceptance"),
        line("rejected attempts", "rejected", count, "attempts - accepted drafts"),
        line("reopened drafts", "reopened", count, "accepted drafts x reopen rate"),
        line("successful tasks", "successful", count, "accepted drafts - reopened drafts"),
        line("net hours released", "hours", inr, "(accepted x minutes saved - rejected x minutes added - reopened x rework) / 60"),
        line("value of released hours (INR)", "value", inr, "net hours x cost per hour; capacity, not cash"),
        line("charges per attempt (INR)", "charges", inr, "attempts x cost per attempt"),
        line("fixed monthly cost (INR)", "fixed", inr, "from the file"),
        line("recurring cost (INR)", "recurring", inr, "charges + fixed monthly cost"),
        line("capacity value after recurring cost (INR)", "net", inr, "value of released hours - recurring cost"),
        line("analyst time on rejected attempts and reopens (INR)", "waste", inr, "minutes added and reworked x cost per hour"),
        ["cost per successful task (INR)"] + [per_task(results[s]) for s in SCENARIOS] + ["(recurring cost + analyst time on rejected attempts and reopens) / successful tasks"],
        line("projected cash effect (INR)", "cash", inr, "value of released hours x cash share"),
        line("cash result after recurring cost (INR)", "cash_result", inr, "projected cash effect - recurring cost"),
    ]


def break_even_rows(parsed: dict, results: dict, be: dict) -> list[list[str]]:
    e, m = parsed["expected"], results["expected"]

    def need(value, text: str, none: str) -> str:
        return text if value is not None else none

    volume = need(be["adoption"], f"{count(be['attempts'] or 0)} attempts a month, {be['adoption']}% of eligible tickets", "not reachable: an attempt does not pay for itself, or it needs more than every eligible ticket")
    acceptance = need(be["acceptance"], f"{be['acceptance']}% of attempts accepted", f"not reachable at {count(m['attempts'])} attempts")
    cash = need(be["cash_share"], f"{be['cash_share']}% of the value of released hours turned into money", "not reachable: even all of the value of released hours would not cover the recurring cost")
    return [["volume", volume, f"{plain(e['adoption'])}% adoption, {count(m['attempts'])} attempts"],
            ["acceptance", acceptance, f"{plain(e['acceptance'])}% accepted, at {count(m['attempts'])} attempts"],
            ["cash share", cash, f"{plain(e['cash_share'])}% cash share"]]


def render(source: str, parsed: dict, results: dict, be: dict, rec: tuple[str, str], recorded: str | None) -> str:
    out = ["Business case for one month of the assist. All money is in Indian rupees (INR) and every figure is synthetic.",
           "These are projections from assumptions, not measured savings and not a guarantee.",
           f"Assumptions are read from {source}. Edit that file and run this command again.", "",
           table(["assumption", "low", "expected", "high", "unit"], assumption_rows(parsed)), ""]
    if recorded:
        out += [recorded, ""]
    out += ["One month, with every input at its low, expected or high value", "",
            table(["item", "low", "expected", "high", "how it is worked out"], month_rows(results)), "",
            "A successful task is an accepted draft that was not reopened. The time an analyst spends reviewing an accepted draft is already inside the minutes saved.",
            "Capacity is hours the team does not have to spend. It becomes money only where Corvane turns it into money (less overtime, fewer contractors, a hire not made).", ""]
    out += ["Break-even, expected case, other inputs as in the file", "", table(["measure", "needs", "the expected case assumes"], break_even_rows(parsed, results, be)), ""]
    key, why = rec
    cases = [[s, inr(results[s]["net"]), inr(results[s]["cash_result"])] for s in SCENARIOS]
    out += ["What the numbers support", "", table(["case", "capacity value after recurring cost (INR)", "cash result after recurring cost (INR)"], cases), "",
            f"recommendation supported: {key}", f"why: {why}.", RULE, ""]
    out.append("Not counted:")
    out += [f"  - {name}: {text}" for name, text in NOT_COUNTED]
    return "\n".join(out)


def as_json(source: str, parsed: dict, results: dict, be: dict, rec: tuple[str, str], measured: dict | None) -> dict:
    def clean(v):
        return str(v) if isinstance(v, Decimal) else v
    return {"source": source, "currency": "INR",
            "assumptions": {t: {k: plain(v) for k, v in parsed[t].items()} for t in parsed},
            "months": {s: {k: clean(v) for k, v in results[s].items()} for s in SCENARIOS},
            "break_even": {k: clean(v) for k, v in be.items()}, "recommendation": rec[0], "why": rec[1],
            "not_counted": [n for n, _ in NOT_COUNTED], "measured": measured}


def evaluate(parsed: dict) -> tuple[dict, dict, tuple[str, str]]:
    results = {s: month(parsed["shared"], parsed[s]) for s in SCENARIOS}
    return results, break_even(parsed["shared"], parsed["expected"], results["expected"]), verdict(results)
