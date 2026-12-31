"""Tests for expiring_soon, written with the change."""
from datetime import date

from app.evidence.rules import expiring_soon


def test_a_plan_ending_in_ten_days_is_expiring_soon():
    assert expiring_soon({"valid_to": date(2026, 11, 11)}, date(2026, 11, 1)) is True


def test_a_plan_ending_in_a_year_is_not_expiring_soon():
    assert expiring_soon({"valid_to": date(2027, 11, 1)}, date(2026, 11, 1)) is False
