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
    if not limit:  # no limit set
        return Allowance(True, None, "unlimited")
    return Allowance(True, limit, "limited")
