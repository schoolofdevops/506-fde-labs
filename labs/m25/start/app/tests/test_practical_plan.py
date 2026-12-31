"""Module 23, test first: the twelve-hour plan, hours against tasks. Pure: no service, no files besides the rules."""
from app.practical import data, plan

RULES = data.rules()

GOOD = """# Twelve-hour plan

## Hours against tasks

| Hours | Block | Task | Planned |
|---|---|---|---|
| 1-2 | Interview the buyer | Interview Imran, choose the reorder decision, write the acceptance test | 2 |
| 3-6 | Reconcile and baseline | Read the ERP with the reused reader and profile, convert cases to pieces, build the baseline | 4 |
| 7-9 | Changed feed and data limit | Adapt the profile to the changed supplier feed and keep prices on the network | 3 |
| 10-11 | Deploy and hand over | Deploy to the sandbox, show recovery, hand the routine to Imran | 2 |
| 12 | Defend | Defend the recommendation to the sponsor, an engineer and Dmitri | 1 |

## Reused component
The reader and the profile file from the Corvane connector.

## Where reuse stops
It carries no quantity and no unit, so cases and pieces never meet in it.
"""


def results(text):
    return {r.id: r for r in plan.evaluate(text, RULES)[1]}


def test_a_good_plan_meets_every_rule_and_adds_to_twelve():
    rows, rs = plan.evaluate(GOOD, RULES)
    assert [r.id for r in rs] == ["blocks", "tasks", "hours", "reuse", "limit"] and all(r.ok for r in rs)
    assert [r["planned"] for r in rows] == [2, 4, 3, 2, 1] and sum(r["planned"] for r in rows) == 12


def test_an_empty_task_fails_the_tasks_rule_and_only_that_rule():
    text = GOOD.replace("Interview Imran, choose the reorder decision, write the acceptance test", "")
    got = results(text)
    assert not got["tasks"].ok and "1-2" in got["tasks"].why and got["hours"].ok and got["blocks"].ok


def test_hours_that_do_not_add_to_twelve_fail_and_say_what_they_add_to():
    got = results(GOOD.replace("| 3 |", "| 4 |"))
    assert not got["hours"].ok and "13" in got["hours"].why


def test_four_blocks_fail_the_blocks_rule():
    text = "\n".join(l for l in GOOD.splitlines() if not l.startswith("| 12 "))
    assert not results(text)["blocks"].ok


def test_a_reused_component_must_be_one_the_engagement_has():
    assert not results(GOOD.replace("The reader and the profile file from the Corvane connector.", "Something from before."))["reuse"].ok


def test_where_reuse_stops_needs_a_sentence():
    assert not results(GOOD.replace("It carries no quantity and no unit, so cases and pieces never meet in it.", "Some."))["limit"].ok


def test_a_planned_cell_that_is_not_a_whole_number_fails_the_hours_rule():
    assert not results(GOOD.replace("| 4 |", "| four |"))["hours"].ok
