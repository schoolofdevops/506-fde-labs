"""Module 23, test first: the rules that decide whether an acceptance test is specific enough. Pure: no service, no files besides the rules.

The rules are data in packs/purchasing/docs/practical.rules.json; these tests pass them in with the figures the seeded ERP gives.
"""
from app.practical import accept, data

RULES = data.rules()
BASE = {"stockout item-days": 17, "expedited purchase orders": 4}

VAGUE = """# Acceptance test

## Decision to improve
Buying

## Measure
Fewer stockouts

## Pass condition
It works better than now

## Unit of measure
Pieces

## Budget limit
Enough to run the plant
"""

SPECIFIC = """# Acceptance test

## Decision to improve
The weekly reorder: which parts to order, how many, and whether to rush one.

## Measure
stockout item-days, counted from the daily warehouse counts of the last 28 days.

## Pass condition
From 17 to at most 8 stockout item-days on the same 28 days.

## Unit of measure
Pieces (each). A case is converted with the pack size on the supplier sheet, for example 1 case = 12 pieces.

## Budget limit
400,000 rupees a week; above it the director signs.
"""


def by_id(text):
    return {r.id: r for r in accept.evaluate(text, BASE, RULES)}


def test_eight_rules_in_a_fixed_order():
    assert [r.id for r in accept.evaluate(SPECIFIC, BASE, RULES)] == ["fields", "decision", "measure", "baseline", "target", "unit", "budget", "promise"]


def test_the_specific_test_meets_every_rule():
    assert [r for r in accept.evaluate(SPECIFIC, BASE, RULES) if not r.ok] == []


def test_the_vague_test_has_its_fields_and_no_promise_but_misses_six_rules():
    got = by_id(VAGUE)
    assert got["fields"].ok and got["promise"].ok
    assert sorted(k for k, r in got.items() if not r.ok) == ["baseline", "budget", "decision", "measure", "target", "unit"]


def test_an_empty_section_fails_the_fields_rule_and_names_it():
    got = by_id(SPECIFIC.replace("400,000 rupees a week; above it the director signs.", ""))
    assert not got["fields"].ok and "Budget limit" in got["fields"].why


def test_the_baseline_must_be_the_figure_the_erp_gives():
    got = by_id(SPECIFIC.replace("From 17 to", "From 19 to"))
    assert not got["baseline"].ok and got["measure"].ok


def test_the_target_must_be_lower_than_the_baseline_and_say_how_far():
    assert not by_id(SPECIFIC.replace("at most 8", "at most 20"))["target"].ok
    assert not by_id(SPECIFIC.replace("at most 8", "about 8"))["target"].ok


def test_the_other_measure_is_read_against_its_own_baseline():
    text = SPECIFIC.replace("stockout item-days, counted", "expedited purchase orders, counted").replace("From 17 to at most 8", "From 4 to at most 2")
    assert [r for r in accept.evaluate(text, BASE, RULES) if not r.ok] == []


def test_a_case_needs_its_conversion_and_the_budget_needs_its_figure():
    assert not by_id(SPECIFIC.replace("1 case = 12 pieces", "a case is bigger"))["unit"].ok
    assert not by_id(SPECIFIC.replace("400,000", "a lot of"))["budget"].ok
    assert by_id(SPECIFIC.replace("400,000", "4,00,000"))["budget"].ok


def test_a_promise_is_refused_anywhere_in_the_text():
    assert not by_id(SPECIFIC + "\nThis will eliminate stockouts.\n")["promise"].ok
    assert not by_id(SPECIFIC.replace("From 17 to at most 8", "From 17 to zero stockouts, at most 0"))["promise"].ok


def test_comments_in_the_template_do_not_count_as_text():
    text = "## Decision to improve\n<!-- reorder -->\n## Measure\n## Pass condition\n## Unit of measure\n## Budget limit\n"
    assert not by_id(text)["decision"].ok


def test_a_reason_never_gives_the_answer_away():
    for r in accept.evaluate(VAGUE, BASE, RULES):
        assert "17" not in r.why and "400000" not in r.why and "400,000" not in r.why
