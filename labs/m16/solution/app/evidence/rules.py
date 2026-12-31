"""What a customer's plan allows. Plain functions, no database, no clock: the caller passes the date."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Allowance:
    allowed: bool
    limit: int | None  # exports a day; None when there is no limit
    reason: str        # unlimited, limited, plan_has_no_export or plan_not_in_force


def export_allowance(ent: dict, on_date: date) -> Allowance:
    """May this customer export on `on_date`, and how many a day? `export_limit_per_day` None means no limit, 0 means none."""
    if not (ent["valid_from"] <= on_date <= ent["valid_to"]):
        return Allowance(False, 0, "plan_not_in_force")
    limit = ent["export_limit_per_day"]
    if limit is None:
        return Allowance(True, None, "unlimited")
    if limit == 0:
        return Allowance(False, 0, "plan_has_no_export")
    return Allowance(True, limit, "limited")


def expiring_soon(ent: dict, today: date, within_days: int = 30) -> bool:
    """True when the plan ends within the next `within_days` days."""
    days_left = (ent["valid_to"] - today).days
    return 0 <= days_left <= within_days
