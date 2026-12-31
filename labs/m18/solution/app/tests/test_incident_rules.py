"""The two rules of the response to a stale-copy incident (module 17). Pure: nothing is running.

may_draft(copy_age_minutes, limit_minutes)    may a draft be offered from a saved copy this old?
affected_tickets(spans, limit_minutes)        which tickets were shown a draft from a copy older than the limit?
"""
from app.incident.rules import affected_tickets, may_draft
from app.observe.rules import STALE_AFTER_MINUTES


def assist(ticket, age, decision="draft", name="assist"):
    return {"name": name, "boundary": "api", "attrs": {"fde.ticket_id": ticket, "fde.copy_age_minutes": age, "fde.ai.decision": decision}}


def test_a_fresh_copy_may_be_drafted_from():
    assert may_draft(5, 60) is True


def test_a_copy_exactly_at_the_limit_is_still_fresh():
    assert may_draft(60, 60) is True


def test_a_copy_one_minute_over_the_limit_is_refused():
    assert may_draft(61, 60) is False


def test_the_default_limit_is_the_one_the_stale_data_alert_uses():
    assert STALE_AFTER_MINUTES == 60
    assert may_draft(61) is False and may_draft(60) is True


def test_a_copy_whose_age_is_not_known_is_refused():
    assert may_draft(None, 60) is False


def test_a_ticket_shown_a_draft_from_an_old_copy_is_affected():
    assert affected_tickets([assist("TKT-1", 180)], 60) == ["TKT-1"]


def test_a_draft_from_a_copy_within_the_limit_is_not_affected():
    assert affected_tickets([assist("TKT-1", 60), assist("TKT-2", 3)], 60) == []


def test_a_page_that_refused_a_draft_is_not_affected():
    assert affected_tickets([assist("TKT-1", 180, decision="none")], 60) == []


def test_each_affected_ticket_is_listed_once_in_the_order_it_was_first_shown_a_draft():
    spans = [assist("TKT-2", 181), assist("TKT-1", 181), assist("TKT-2", 190), assist("TKT-3", 20)]
    assert affected_tickets(spans, 60) == ["TKT-2", "TKT-1"]


def test_a_span_that_is_not_an_assist_run_is_ignored():
    assert affected_tickets([assist("TKT-1", 180, name="db evidence.gather")], 60) == []
