"""Tests the coding assistant did not write for expiring_soon (module 9, optional)."""
from datetime import date

from app.evidence.rules import expiring_soon

TODAY = date(2026, 11, 1)


def ends(days):
    return {"valid_to": date.fromordinal(TODAY.toordinal() + days)}


def test_a_plan_that_ends_today_is_still_in_force_and_is_flagged():
    assert expiring_soon(ends(0), TODAY) is True


def test_a_plan_that_ended_yesterday_is_not_flagged_as_expiring():
    assert expiring_soon(ends(-1), TODAY) is False


def test_thirty_days_is_inside_the_window_and_thirty_one_is_not():
    assert expiring_soon(ends(30), TODAY) is True
    assert expiring_soon(ends(31), TODAY) is False
