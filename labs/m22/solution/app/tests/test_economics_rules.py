"""The cost of one successful task (module 20). Pure: nothing is running.

cost_per_accepted(total_cost, accepted)    the cost divided by the successful tasks, rounded half up to two decimals, or a refusal
"""
from decimal import Decimal

import pytest

from app.economics.money import money
from app.economics.rules import MIN_ACCEPTED, cost_per_accepted


def test_a_typical_month_is_rounded_to_two_decimals():
    assert cost_per_accepted(Decimal("39400"), 1350) == Decimal("29.19")


def test_a_tie_in_the_third_decimal_rounds_up():
    # 26.75 / 10 is exactly 2.675. A binary float rounds it to 2.67; money is rounded half up from the exact value: 2.68.
    assert str(cost_per_accepted(Decimal("26.75"), 10)) == "2.68"


def test_exactly_the_minimum_is_enough_and_both_decimals_print():
    assert str(cost_per_accepted(Decimal("100"), MIN_ACCEPTED)) == "10.00"


def test_the_answer_is_a_decimal_not_a_float():
    assert isinstance(cost_per_accepted(Decimal("39400"), 1350), Decimal)


def test_no_successful_tasks_is_refused_not_divided():
    with pytest.raises(ValueError):
        cost_per_accepted(Decimal("39400"), 0)


def test_fewer_than_the_minimum_is_refused():
    with pytest.raises(ValueError):
        cost_per_accepted(Decimal("39400"), MIN_ACCEPTED - 1)


def test_a_negative_count_is_refused():
    with pytest.raises(ValueError):
        cost_per_accepted(Decimal("100"), -5)


def test_a_negative_cost_is_refused():
    with pytest.raises(ValueError):
        cost_per_accepted(Decimal("-100"), 50)


def test_the_refusal_names_the_count_and_the_limit():
    with pytest.raises(ValueError) as e:
        cost_per_accepted(Decimal("39400"), 9)
    assert "9" in str(e.value) and str(MIN_ACCEPTED) in str(e.value)


def test_the_money_helper_rounds_half_up_from_the_exact_value():
    assert money(Decimal("2.675")) == Decimal("2.68") and str(money(Decimal("2.675"))) == "2.68"


def test_the_money_helper_does_not_go_through_a_float():
    assert money(Decimal("1.005")) == Decimal("1.01")   # round(1.005, 2) is 1.0 with a float
    with pytest.raises(TypeError):
        money(2.675)


def test_the_limit_is_ten_successful_tasks():
    assert MIN_ACCEPTED == 10
