"""The funnel, the comparison and the before-and-after view (module 19). Pure: nothing is running. The report is given a reference
describe, so these tests do not depend on what the learner has written."""
import pytest

from app.metrics import report, store


def reference(n, d):
    if d == 0:
        return "0 of 0 (no cases)"
    if d < 10:
        return f"{n} of {d} (under 10 cases: no percentage)"
    return f"{n} of {d} ({report.percent(n, d)})"


@pytest.fixture(autouse=True)
def reference_describe(monkeypatch):
    monkeypatch.setattr(report, "describe", reference)


FACTS = {"opened": 21, "sessions": 21, "served": 21, "eligible": 9, "opened_draft": 5, "as_is": 1, "with_edits": 2, "rejected": 2, "kept": 2,
         "completed": 21, "no_draft_log": 12, "no_draft_spans": 12, "no_draft_sessions": 12, "units": 900}


def by_name(result, group, arm):
    return next(c for c in result if c["group"] == group and c["arm"] == arm)


def test_a_table_has_a_header_row_columns_two_spaces_apart_and_no_trailing_spaces():
    text = report.table(["measure", "result"], [["a", "1 of 2"], ["longer name", "3 of 4"]])
    lines = text.split("\n")
    assert lines[0].startswith("measure      result")
    assert all(line == line.rstrip() for line in lines)


def test_a_median_needs_ten_finished_cases():
    assert report.minutes_text(list(range(9))) == "-"
    assert report.minutes_text([5] * 10) == "5"
    assert report.median([1, 2, 3, 4]) == 2.5


def test_a_decimal_ratio_rounds_half_up_and_says_n_a_for_nothing():
    assert report.tenths(1, 16) == "0.1" and report.tenths(5, 2) == "2.5" and report.tenths(1234, 9) == "137.1" and report.tenths(1, 0) == "n/a"


def test_the_funnel_rows_use_the_right_denominators():
    rows = {r[0]: r for r in report.funnel_rows(FACTS)}
    assert rows["eligible cases (a draft was offered)"][1] == "9 of 21 (42.9%)"
    assert rows["accepted, as the application counts it"][1] == "3 of 9 (under 10 cases: no percentage)"
    assert rows["  sent with edits"][1:] == ["2 of 3 (under 10 cases: no percentage)", "accepted drafts"]
    assert rows["accepted, out of every ticket opened"][1] == "3 of 21 (14.3%)"


def test_the_funnel_says_when_the_sources_disagree():
    assert "they agree" in report.render_funnel(FACTS)
    assert "THEY DISAGREE" in report.render_funnel({**FACTS, "no_draft_spans": 11})


def test_the_comparison_counts_eligible_cases_of_the_pilot_weeks():
    result = report.compare(store.file_rows(), "all")
    shown, rest = by_name(result, "all eligible cases", "shown"), by_name(result, "all eligible cases", "not shown")
    assert (shown["cases"], shown["completed"], shown["reopened"], shown["median_minutes"]) == (86, 82, 7, 18)
    assert (rest["cases"], rest["completed"], rest["reopened"], rest["median_minutes"]) == (82, 80, 9, 19)


def test_split_by_level_the_shown_group_is_faster_in_both_levels():
    result = report.compare(store.file_rows(), "level")
    assert by_name(result, "new", "shown")["median_minutes"] < by_name(result, "new", "not shown")["median_minutes"]
    assert by_name(result, "experienced", "shown")["median_minutes"] < by_name(result, "experienced", "not shown")["median_minutes"]


def test_a_cell_under_ten_finished_cases_has_no_median():
    result = report.compare(store.file_rows(), "category")
    assert by_name(result, "bug_report", "shown")["median_minutes"] is None
    assert by_name(result, "bug_report", "shown")["cases"] == 1


def test_the_comparison_says_what_it_does_not_show():
    text = report.render_compare(store.file_rows(), "all")
    assert "seeded practice data" in text and "does not show" in text and "chose it" in text


def test_the_shown_group_is_mostly_new_analysts_and_the_other_is_not():
    mix = report.level_mix(store.file_rows())
    assert mix["shown"] == [48, 86] and mix["not_shown"] == [13, 82]


def test_before_and_after_pooled_and_by_case_type():
    rows = store.file_rows()
    pooled = {c["period"]: c for c in report.before_after(rows, "all")}
    assert (pooled["before"]["cases"], pooled["before"]["median_minutes"], pooled["before"]["reopened"]) == (280, 29, 30)
    assert (pooled["after"]["cases"], pooled["after"]["median_minutes"], pooled["after"]["reopened"]) == (280, 21, 28)
    assert report.mix_change(rows) == ("how_to", "6.8%", "30.7%")
    assert "part of it is a change in which cases arrived" in report.render_before_after(rows, "category")


def test_the_funnel_prints_a_plain_line_when_the_release_log_was_emptied_after_the_observation(monkeypatch):
    def strict(n, d):  # the contract of rates.describe: a count over its total is refused
        if n < 0 or n > d:
            raise ValueError(f"{n} of {d} is not a count out of a total")
        return reference(n, d)
    monkeypatch.setattr(report, "describe", strict)
    emptied = {**FACTS, "served": 0, "eligible": 0, "units": 0, "no_draft_log": 0}   # the sessions are stored, the release log is empty
    text = report.render_funnel(emptied)
    assert "ValueError" not in text and "is not a count" not in text
    assert {r[0]: r[1] for r in report.funnel_rows(emptied)}["opened the draft"].startswith("5 of 0 (no rate")
    assert "release log was emptied" in text and "uv run python -m app.metrics load" in text
    assert "release log was emptied" not in report.render_funnel(FACTS)
