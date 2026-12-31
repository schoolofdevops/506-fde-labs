"""The business case model (module 20). Pure: nothing is running. It reads the course's assumptions file and works one month out."""
import json
from decimal import Decimal
from fractions import Fraction
from math import ceil
from pathlib import Path

import pytest

from app.economics import model
from app.economics.money import count, inr, money, tenths_up, whole

def reference(total_cost, accepted):
    """The reference cost per successful task, so these tests do not depend on what the learner has written in rules.py."""
    if total_cost < 0 or accepted < 10:
        raise ValueError(f"{accepted} successful tasks is under 10: too few to divide a cost by")
    return money(total_cost / accepted)


@pytest.fixture(autouse=True)
def reference_rule(monkeypatch):
    monkeypatch.setattr(model, "cost_per_accepted", reference)


DEFAULT = (Path(model.__file__).with_name("assumptions.default.toml")).read_text(encoding="utf-8")
EXPECTED_BLOCK = "[expected]\nadoption = 60\nacceptance = 75"


def parsed(adoption: int = 60, acceptance: int = 75, extra: dict | None = None) -> dict:
    text = DEFAULT.replace(EXPECTED_BLOCK, f"[expected]\nadoption = {adoption}\nacceptance = {acceptance}")
    for old, new in (extra or {}).items():
        assert old in text, old
        text = text.replace(old, new)
    return model.parse(text)


def expected_month(p: dict) -> dict:
    return model.month(p["shared"], p["expected"])


def test_the_outline_exercise_at_60_percent_adoption():
    m = expected_month(parsed())
    assert (m["attempts"], m["accepted"], m["rejected"]) == (1800, 1350, 450)
    assert (m["hours"], m["value"], m["recurring"], m["net"]) == (Decimal("82.50"), Decimal("74250.00"), Decimal("39400.00"), Decimal("34850.00"))


def test_the_outline_exercise_at_30_percent_adoption():
    m = expected_month(parsed(adoption=30))
    assert (m["attempts"], m["accepted"], m["rejected"]) == (900, 675, 225)
    assert (m["hours"], m["value"], m["recurring"], m["net"]) == (Decimal("41.25"), Decimal("37125.00"), Decimal("32200.00"), Decimal("4925.00"))


def test_cost_per_successful_task_counts_the_time_spent_on_rejected_attempts():
    m = expected_month(parsed())
    assert m["waste"] == Decimal("6750.00") and m["per_task"] == Decimal("34.19")   # (39,400 + 6,750) / 1,350 is 34.185...


def test_a_range_has_a_low_an_expected_and_a_high_month():
    results, be, rec = model.evaluate(parsed())
    assert [results[s]["attempts"] for s in model.SCENARIOS] == [900, 1800, 2400]
    assert results["low"]["net"] < 0 < results["expected"]["net"] < results["high"]["net"]


def test_capacity_and_cash_are_different_lines():
    m = expected_month(parsed())
    assert m["cash"] == Decimal("18562.50") and m["cash_result"] == Decimal("-20837.50") and m["net"] > 0 > m["cash_result"]


def test_a_decimal_rate_is_read_exactly_not_as_a_float():
    p = parsed(extra={"[expected]\nadoption = 60\nacceptance = 75\nminutes_saved = 4\nminutes_lost = 1\nhourly_rate = 900\ncost_per_attempt = 8":
                      "[expected]\nadoption = 60\nacceptance = 75\nminutes_saved = 4\nminutes_lost = 1\nhourly_rate = 900\ncost_per_attempt = 0.15"})
    assert expected_month(p)["charges"] == Decimal("270.00")   # 1800 x 0.15; with floats the product is 270.00000000000006 or close to it


def test_the_break_even_quotient_is_exact_where_a_float_rounds_the_wrong_way():
    assert ceil(4900 / 2 / (700 * (1 - 0.3))) == 6   # the float trap: 700 * (1 - 0.3) is 489.99999999999994
    assert model.attempts_to_break_even(Fraction(4900, 2), Fraction(700) * (1 - Fraction("0.3"))) == 5


def test_an_attempt_that_does_not_pay_for_itself_never_breaks_even():
    assert model.attempts_to_break_even(Fraction(25000), Fraction(-3)) is None
    assert model.attempts_to_break_even(Fraction(25000), Fraction(0)) is None


def test_the_break_even_of_the_exercise():
    p = parsed()
    results, be, rec = model.evaluate(p)
    assert be["attempts"] == 752 and be["adoption"] == Decimal("25.1") and be["acceptance"] == Decimal("49.2") and be["cash_share"] == Decimal("53.1")


def test_a_break_even_that_cannot_be_reached_says_none():
    p = parsed(acceptance=60, adoption=30)
    results, be, rec = model.evaluate(p)
    assert be["cash_share"] is None   # the released hours are worth less than the recurring cost
    assert be["acceptance"] == Decimal("67.8")


def test_the_recommendation_moves_when_one_assumption_changes():
    assert model.evaluate(parsed())[2][0] == "renew"
    assert model.evaluate(parsed(adoption=30))[2][0] == "renew"
    assert model.evaluate(parsed(adoption=30, acceptance=60))[2][0] == "redesign"


def test_rising_reopens_turn_the_exercise_negative_and_double_the_cost_per_task():
    p = parsed(extra={"[expected]\nadoption = 60\nacceptance = 75\nminutes_saved = 4\nminutes_lost = 1\nhourly_rate = 900\ncost_per_attempt = 8\nreopen_rate = 0":
                      "[expected]\nadoption = 60\nacceptance = 75\nminutes_saved = 4\nminutes_lost = 1\nhourly_rate = 900\ncost_per_attempt = 8\nreopen_rate = 10"})
    m = expected_month(p)
    assert m["reopened"] == 135 and m["successful"] == 1215 and m["net"] < 0 and m["per_task"] > Decimal("70")


def _case(net, cash_result=Decimal("0.00")):
    return {"net": Decimal(net), "cash_result": Decimal(cash_result)}


@pytest.mark.parametrize("low,expected,high,want", [
    ("-1", "-1", "-1", "stop"), ("-1", "0", "5", "redesign"), ("-1", "5", "9", "renew"),
    ("1", "5", "9", "renew"), ("1", "5", "9", "expand")])
def test_the_rule_gives_one_of_four_answers(low, expected, high, want):
    cash = "10" if want == "expand" else "-10"
    assert model.verdict({"low": _case(low), "expected": _case(expected, cash), "high": _case(high)})[0] == want


def test_too_few_successful_tasks_give_no_cost_per_task_and_say_why():
    m = model.month(parsed()["shared"], parsed(adoption=0)["expected"])
    assert m["successful"] < 10 and m["per_task"] is None and "too few" in m["per_task_why"]


def test_whole_tickets_and_money_round_half_up():
    assert [whole(Fraction(5, 2)), whole(Fraction(-5, 2)), whole(Fraction(7, 3))] == [3, -3, 2]
    assert [str(money(Decimal("0.125"))), str(money(Decimal("-0.125"))), str(money(Fraction(1, 3)))] == ["0.13", "-0.13", "0.33"]
    assert str(tenths_up(Fraction(2506, 100))) == "25.1" and str(tenths_up(Fraction(250, 10))) == "25.0"


def test_amounts_print_with_separators_and_keep_their_decimals():
    assert [inr(Decimal("34850.00")), inr(Decimal("-5200.00")), inr(Decimal("0.00")), count(1800)] == ["34,850.00", "-5,200.00", "0.00", "1,800"]


@pytest.mark.parametrize("old,new,word", [
    ("\n[low]", "\n[lo]", "[low] is missing"), ("adoption = 60", "adoptoin = 60", "adoptoin"), ("acceptance = 75", "acceptance = -1", "negative"),
    ("acceptance = 75", "acceptance = 175", "100"), ("acceptance = 75", "acceptance = \"75\"", "number"), ("eligible_per_month = 3000", "eligible_per_month = 9000", "eligible_per_month")])
def test_a_file_that_cannot_be_used_says_which_table_and_name(old, new, word):
    with pytest.raises(model.AssumptionError) as e:
        model.parse(DEFAULT.replace(old, new, 1))
    assert word in str(e.value)


def test_a_missing_value_is_named():
    with pytest.raises(model.AssumptionError) as e:
        model.parse(DEFAULT.replace("cash_share = 25              # nobody at Corvane has agreed to turn any hour into money\n", ""))
    assert "[expected] has no `cash_share`" in str(e.value)


def test_the_printed_result_has_header_rows_says_what_it_rests_on_and_what_it_leaves_out():
    p = parsed()
    results, be, rec = model.evaluate(p)
    text = model.render("deliverables/support/assumptions.toml", p, results, be, rec, "recorded text")
    lines = text.splitlines()
    assert "assumption" in text and "low" in text and "expected" in text and "high" in text
    assert all(l == l.rstrip() for l in lines)
    for must in ("Indian rupees (INR)", "synthetic", "not measured savings", "not a guarantee", "recorded text", "recommendation supported: renew", "Not counted:", "implementation:"):
        assert must in text, must
    assert "{" not in text and "dict" not in text
    assert "cash saved" not in text, "a projected figure is not labelled as saved"


def test_the_json_has_every_month_the_break_even_and_the_recommendation():
    p = parsed()
    doc = model.as_json("f.toml", p, *model.evaluate(p), None)
    json.dumps(doc)
    assert doc["recommendation"] == "renew" and set(doc["months"]) == {"low", "expected", "high"} and doc["months"]["expected"]["net"] == "34850.00"
    assert doc["months"]["expected"]["per_task"] == "34.19" and doc["break_even"]["adoption"] == "25.1" and doc["currency"] == "INR"
