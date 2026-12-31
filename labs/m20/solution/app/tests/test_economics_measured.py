"""The recorded and practice figures printed beside the assumptions (module 20). Pure: nothing is running; the practice file is read from disk."""
from fractions import Fraction

from app.economics import measured
from app.metrics import store

FUNNEL = {"opened": 21, "served": 21, "eligible": 9, "as_is": 1, "with_edits": 2, "rejected": 2, "units": 900}


def test_the_practice_weeks_give_the_attempts_and_the_acceptance_the_file_holds():
    p = measured.practice_figures(store.file_rows())
    assert (p["first_week"], p["last_week"], p["cases"]) == (5, 8, 168)
    assert (p["attempts"], p["accepted"], p["rejected"]) == (67, 50, 17)
    assert (p["reopened_shown"], p["finished_shown"]) == (7, 82)


def test_the_observation_counts_an_attempt_as_a_draft_that_was_accepted_or_rejected():
    o = measured.observation_figures(FUNNEL, 36)
    assert (o["attempts"], o["accepted"], o["rejected"], o["calls"], o["units"]) == (5, 3, 2, 36, 900)


def test_a_count_that_does_not_add_up_is_said_in_words_and_the_report_goes_on():
    assert "does not add up" in measured.safe(12, 9)
    assert measured.safe(3, 5) == "3 of 5 (under 10 cases: no percentage)"


def test_a_count_that_does_not_add_up_names_the_commands_that_count_again():
    text = measured.safe(5, 0)
    assert text.startswith("5 of 0 (does not add up") and "uv run python -m app.adoption migrate" in text and "uv run python -m app.metrics load" in text
    assert "check the load" not in text


def test_the_table_labels_each_figure_as_recorded_or_practice_data_and_never_prints_a_percentage_under_ten_cases():
    text = measured.render_recorded({"observation": measured.observation_figures(FUNNEL, 36), "practice": measured.practice_figures(store.file_rows())}, Fraction(8))
    assert "recorded (observation)" in text and "practice data (seeded)" in text and "seeded practice data" in text
    assert "3 of 5 (under 10 cases: no percentage)" in text and "50 of 67 (74.6%)" in text and "67 of 168 (39.9%)" in text
    assert "7 of 82 (8.5%)" in text and "1.7 per run" in text and "44.44 INR per 1,000" in text
    assert all(l == l.rstrip() for l in text.splitlines())


def test_with_nothing_loaded_the_report_says_how_to_load_it():
    text = measured.render_recorded(None, Fraction(8))
    assert "uv run python -m app.metrics load" in text


def test_no_spend_units_means_no_implied_price():
    f = dict(FUNNEL, units=0)
    text = measured.render_recorded({"observation": measured.observation_figures(f, 0), "practice": measured.practice_figures(store.file_rows())}, Fraction(8))
    assert "per 1,000" not in text
