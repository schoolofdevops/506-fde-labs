"""The seeded practice weeks (module 19). Pure: reads the file only. SEEDED PRACTICE DATA, not Corvane's cases."""
from collections import Counter

from app.metrics import store
from app.metrics.report import CATEGORIES, LEVELS


def rows():
    return store.file_rows()


def test_there_are_eight_weeks_of_seventy_cases():
    assert len(rows()) == 560
    assert Counter(r["week"] for r in rows()) == {w: 70 for w in range(1, 9)}


def test_nobody_is_shown_the_assist_before_week_five():
    assert not [r for r in rows() if r["week"] < 5 and (r["exposed"] or r["used"])]


def test_each_step_of_the_funnel_sits_inside_the_one_before():
    for r in rows():
        assert r["exposed"] <= r["eligible"] and r["used"] <= r["exposed"], r
        assert r["as_is"] + r["edited"] + r["rejected"] == r["used"], r


def test_minutes_exist_only_for_finished_cases_and_reopens_only_follow_a_finish():
    for r in rows():
        assert (r["minutes"] is not None) == bool(r["completed"]), r
        assert r["reopened"] <= r["completed"], r


def test_the_case_types_and_levels_are_the_known_ones():
    assert {r["category"] for r in rows()} == set(CATEGORIES)
    assert {r["level"] for r in rows()} == set(LEVELS)


def test_the_mix_of_case_types_changes_between_week_four_and_week_five():
    share = lambda lo, hi, c: sum(r["category"] == c for r in rows() if lo <= r["week"] <= hi)  # noqa: E731
    assert share(1, 4, "how_to") < 30 < 70 < share(5, 8, "how_to")
    assert share(1, 4, "bug_report") > 2 * share(5, 8, "bug_report")
