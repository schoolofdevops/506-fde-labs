"""The two observe rules (module 16). Pure functions: nothing is running and no database is needed.

freshness(synced_at, now, limit_minutes)  "fresh" or "stale"
alert_for(measures)                       None while nothing needs a decision, otherwise the alert to send
"""
from datetime import datetime, timedelta, timezone

from app.observe import rules

NOW = datetime(2026, 1, 12, 9, 0, tzinfo=timezone.utc)


def measures(**changes):
    return {"requests": 20, "errors": 0, "p95_ms": 300, "stale": 0, "synced": 60, **changes}


def test_freshness_a_copy_synced_a_few_minutes_ago_is_fresh():
    assert rules.freshness(NOW - timedelta(minutes=5), NOW) == "fresh"


def test_freshness_a_copy_older_than_the_limit_is_stale():
    assert rules.freshness(NOW - timedelta(minutes=rules.STALE_AFTER_MINUTES + 1), NOW) == "stale"


def test_freshness_a_copy_exactly_at_the_limit_is_still_fresh():
    assert rules.freshness(NOW - timedelta(minutes=rules.STALE_AFTER_MINUTES), NOW) == "fresh"


def test_freshness_the_limit_can_be_given():
    assert rules.freshness(NOW - timedelta(minutes=11), NOW, limit_minutes=10) == "stale"


def test_freshness_a_copy_stamped_in_the_future_is_fresh():
    assert rules.freshness(NOW + timedelta(minutes=5), NOW) == "fresh"


def test_alert_when_everything_is_inside_its_limit_there_is_nothing_to_decide():
    assert rules.alert_for(measures()) is None


def test_alert_too_few_requests_are_not_judged_for_availability_or_latency():
    assert rules.alert_for(measures(requests=rules.MIN_REQUESTS - 1, errors=rules.MIN_REQUESTS - 1, p95_ms=9000)) is None


def test_alert_availability_below_the_floor_names_the_failed_requests():
    a = rules.alert_for(measures(requests=100, errors=2))
    assert a and a["name"] == "availability" and "2 of 100" in a["fact"]


def test_alert_availability_exactly_at_the_floor_is_not_an_alert():
    assert rules.alert_for(measures(requests=100, errors=100 - rules.AVAILABILITY_MIN_PCT)) is None


def test_alert_stale_data_over_the_share_names_the_counts_and_the_age():
    a = rules.alert_for(measures(stale=30, synced=60))
    assert a and a["name"] == "stale-data" and "30 of 60" in a["fact"] and str(rules.STALE_AFTER_MINUTES) in a["fact"]


def test_alert_stale_data_exactly_at_the_share_is_not_an_alert():
    assert rules.alert_for(measures(stale=6, synced=60)) is None


def test_alert_stale_data_is_judged_even_when_no_request_came_in():
    a = rules.alert_for(measures(requests=0, stale=60, synced=60))
    assert a and a["name"] == "stale-data"


def test_alert_latency_over_the_limit_names_the_p95_and_the_limit():
    a = rules.alert_for(measures(p95_ms=3100))
    assert a and a["name"] == "latency" and "3100" in a["fact"] and str(rules.P95_LIMIT_MS) in a["fact"]


def test_alert_latency_exactly_at_the_limit_is_not_an_alert():
    assert rules.alert_for(measures(p95_ms=rules.P95_LIMIT_MS)) is None


def test_alert_the_most_urgent_comes_first():
    assert rules.alert_for(measures(requests=100, errors=50, stale=60, p95_ms=9000))["name"] == "availability"
    assert rules.alert_for(measures(stale=60, p95_ms=9000))["name"] == "stale-data"


def test_alert_every_alert_tells_the_operator_what_to_decide_and_who_decides():
    for m in (measures(requests=100, errors=50), measures(stale=60), measures(p95_ms=9000)):
        a = rules.alert_for(m)
        assert a["decide"].startswith("Decide:") and a["decide"].endswith("?") and " or " in a["decide"]
        assert a["owner"] in ("kenji", "anjali", "tomas", "farah") and a["if_ignored"]
