"""How a rate is written down (module 19). Pure: nothing is running.

describe(numerator, denominator)    both counts, then a percentage only when there are at least 10 cases
"""
import pytest

from app.metrics.rates import MIN_CASES, describe


def test_it_prints_both_counts_before_the_percentage():
    assert describe(62, 140).startswith("62 of 140")


def test_a_percentage_has_one_decimal():
    assert describe(62, 140) == "62 of 140 (44.3%)"


def test_a_half_rounds_up():
    assert describe(1, 16) == "1 of 16 (6.3%)"


def test_exactly_ten_cases_get_a_percentage():
    assert describe(3, 10) == "3 of 10 (30.0%)"


def test_nine_cases_get_no_percentage():
    assert describe(3, 9) == "3 of 9 (under 10 cases: no percentage)"


def test_one_case_gets_no_percentage():
    assert describe(1, 1) == "1 of 1 (under 10 cases: no percentage)"


def test_no_cases_is_said_in_words():
    assert describe(0, 0) == "0 of 0 (no cases)"


def test_none_of_many_is_zero_percent():
    assert describe(0, 40) == "0 of 40 (0.0%)"


def test_all_of_many_is_a_hundred_percent():
    assert describe(40, 40) == "40 of 40 (100.0%)"


def test_a_count_that_cannot_be_is_refused():
    with pytest.raises(ValueError):
        describe(5, 3)
    with pytest.raises(ValueError):
        describe(-1, 10)


def test_the_limit_is_ten_cases():
    assert MIN_CASES == 10
