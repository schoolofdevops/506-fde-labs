"""Tests for the rule that settles which source governs (module 10). You write this file in Part B.

Run them with:  uv run pytest app/tests/test_governing.py     They need nothing running.
"""
from app.ai.policy import enough_evidence, governing


def item(id, authority, effective_date, topic):
    return {"id": id, "authority": authority, "effective_date": effective_date, "topic": topic}


TICKET = item("ev-ticketing-1", None, "2026-10-29", None)
POLICY = item("ev-documents-1", "policy", "2026-10-20", "password_reset")
OLD_RUNBOOK = item("ev-documents-3", "runbook", "2026-04-01", "password_reset")
NEW_RUNBOOK = item("ev-documents-4", "runbook", "2026-10-05", "password_reset")
RESOLUTION = item("ev-resolutions-1", "past_resolution", "2026-10-24", "password_reset")
OTHER_TOPIC = item("ev-documents-2", "runbook", "2026-10-01", "sso_lockout")


def ids(found):
    return [i["id"] for i in found]


def test_a_policy_governs_over_a_newer_past_resolution():
    ruling = governing([TICKET, POLICY, RESOLUTION])
    assert ids(ruling.in_use) == ["ev-ticketing-1", "ev-documents-1"]
    assert [(s["item"]["id"], s["winner"]["id"], s["why"]) for s in ruling.set_aside] == [("ev-resolutions-1", "ev-documents-1", "authority")]


def test_between_two_runbooks_the_newer_one_governs():
    ruling = governing([TICKET, OLD_RUNBOOK, NEW_RUNBOOK])
    assert ids(ruling.in_use) == ["ev-ticketing-1", "ev-documents-4"]
    assert [(s["item"]["id"], s["why"]) for s in ruling.set_aside] == [("ev-documents-3", "date")]


def test_items_on_other_topics_and_system_records_stay_in_use():
    ruling = governing([TICKET, POLICY, OTHER_TOPIC, OLD_RUNBOOK, NEW_RUNBOOK, RESOLUTION])
    assert ids(ruling.in_use) == ["ev-ticketing-1", "ev-documents-1", "ev-documents-2"]
    assert len(ruling.set_aside) == 3


def test_a_ticket_with_only_system_records_is_not_enough_evidence():
    assert enough_evidence([TICKET]) is False
    assert enough_evidence([TICKET, POLICY]) is True
