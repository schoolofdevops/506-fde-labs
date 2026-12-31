"""The entitlement rule: does this customer's plan allow exports, and how many a day? (module 9)

The rule is a pure function, so these tests need nothing running. All data is synthetic.
"""
from datetime import date

from app.evidence.rules import export_allowance


def plan(limit, valid_from=date(2026, 1, 1), valid_to=date(2026, 12, 31)):
    return {"export_limit_per_day": limit, "valid_from": valid_from, "valid_to": valid_to}


def test_a_plan_with_zero_exports_does_not_allow_them():
    got = export_allowance(plan(0), date(2026, 10, 5))
    assert (got.allowed, got.limit, got.reason) == (False, 0, "plan_has_no_export")


def test_no_limit_at_all_means_unlimited():
    got = export_allowance(plan(None), date(2026, 10, 5))
    assert (got.allowed, got.limit, got.reason) == (True, None, "unlimited")


def test_the_last_day_of_the_plan_still_counts():
    assert export_allowance(plan(10, valid_to=date(2026, 10, 5)), date(2026, 10, 5)).allowed is True


def test_the_day_after_the_plan_ends_is_not_covered():
    got = export_allowance(plan(10, valid_to=date(2026, 10, 5)), date(2026, 10, 6))
    assert (got.allowed, got.reason) == (False, "plan_not_in_force")
