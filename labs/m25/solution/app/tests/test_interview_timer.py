"""Module 25, test first: the clock of the timed exercise. Pure: a file in a temp folder, the time passed in.

The clock records a start and a stop from your own run. It prints the elapsed time next to a practice target and never decides pass or fail from it.
"""
from datetime import datetime, timedelta, timezone

from app.interview import timer

T0 = datetime(2026, 12, 14, 9, 0, 0, tzinfo=timezone.utc)


def test_start_writes_the_start_in_utc_and_no_stop(tmp_path):
    f = tmp_path / "var" / "interview-timer.json"
    record = timer.start(f, T0)
    assert record == {"start": "2026-12-14T09:00:00Z"} and timer.read(f) == record


def test_stop_records_the_stop_and_the_elapsed_time_is_the_difference(tmp_path):
    f = tmp_path / "t.json"
    timer.start(f, T0)
    record = timer.stop(f, T0 + timedelta(minutes=12, seconds=41))
    assert record == {"start": "2026-12-14T09:00:00Z", "stop": "2026-12-14T09:12:41Z"}
    assert timer.elapsed(record) == 761 and timer.clock(761) == "12:41"


def test_a_stop_with_no_start_is_refused_with_what_to_do(tmp_path):
    try:
        timer.stop(tmp_path / "t.json", T0)
    except timer.TimerError as e:
        assert "start the clock first" in str(e) and "timer start" in str(e)
    else:
        raise AssertionError("a stop with no start was accepted")


def test_a_second_stop_keeps_the_first(tmp_path):
    f = tmp_path / "t.json"
    timer.start(f, T0)
    first = timer.stop(f, T0 + timedelta(minutes=5))
    assert timer.stop(f, T0 + timedelta(hours=3)) == first


def test_a_new_start_clears_an_earlier_stop(tmp_path):
    f = tmp_path / "t.json"
    timer.start(f, T0)
    timer.stop(f, T0 + timedelta(minutes=5))
    assert timer.start(f, T0 + timedelta(hours=1)) == {"start": "2026-12-14T10:00:00Z"}


def test_elapsed_is_none_until_there_is_a_stop():
    assert timer.elapsed({"start": "2026-12-14T09:00:00Z"}) is None
    assert timer.elapsed(None) is None


def test_clock_writes_minutes_and_two_digit_seconds():
    assert [timer.clock(s) for s in (0, 9, 60, 61, 899, 900, 3600, 36000)] == ["0:00", "0:09", "1:00", "1:01", "14:59", "15:00", "60:00", "600:00"]


def test_the_verdict_compares_with_the_target_and_says_it_is_not_a_condition():
    assert "within the practice target of 15:00" in timer.verdict(761, 15)
    assert "over the practice target of 15:00 by 3:10" in timer.verdict(1090, 15)
    assert "not a condition" in timer.verdict(761, 15) and "not a condition" in timer.verdict(36000, 15)


def test_ten_hours_is_a_valid_record_because_the_time_is_not_a_condition(tmp_path):
    f = tmp_path / "t.json"
    timer.start(f, T0)
    record = timer.stop(f, T0 + timedelta(hours=10))
    assert timer.problems(record) == [] and timer.elapsed(record) == 36000


def test_problems_names_what_is_missing_or_out_of_order():
    assert timer.problems(None) == ["there is no clock record yet: run timer start"]
    assert timer.problems({"start": "2026-12-14T09:00:00Z"}) == ["the clock was started and never stopped: run timer stop"]
    assert timer.problems({"start": "2026-12-14T09:10:00Z", "stop": "2026-12-14T09:00:00Z"}) == ["the stop is earlier than the start"]
    assert timer.problems({"start": "yesterday", "stop": "2026-12-14T09:00:00Z"}) == ["the start is not a time written as 2026-12-14T09:00:00Z"]


def test_a_damaged_file_is_an_error_not_a_crash(tmp_path):
    f = tmp_path / "t.json"
    f.write_text("{not json", encoding="utf-8")
    try:
        timer.read(f)
    except timer.TimerError as e:
        assert "cannot be read" in str(e)
    else:
        raise AssertionError("a damaged file was accepted")
