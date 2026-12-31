"""The rule that sorts one ticket session (module 18). Pure: nothing is running.

classify(events)    used, trust, placement or not_eligible
"""
from app.adoption.rules import classify


def session(*events, offered=True):
    """A session: the `opened` event, then the (seconds, name) or (seconds, name, extra) events given."""
    first = {"t_s": 0, "event": "opened", "draft_offered": offered}
    return [first] + [{"t_s": e[0], "event": e[1], **(e[2] if len(e) > 2 else {})} for e in events]


def opened_and_sent(edit_pct):
    return session((10, "assist_in_view"), (15, "assist_opened"), (40, "draft_used", {"edit_pct": edit_pct}), (50, "sent"))


def test_a_ticket_with_no_draft_offered_is_not_eligible():
    assert classify(session((6, "typed"), (60, "sent"), offered=False)) == "not_eligible"


def test_a_draft_opened_and_sent_unchanged_is_used():
    assert classify(opened_and_sent(0)) == "used"


def test_a_draft_sent_with_light_edits_is_used():
    assert classify(opened_and_sent(20)) == "used"


def test_a_draft_with_exactly_half_of_it_rewritten_is_still_used():
    assert classify(opened_and_sent(50)) == "used"


def test_a_draft_with_more_than_half_rewritten_is_low_trust():
    assert classify(opened_and_sent(51)) == "trust"


def test_a_draft_that_was_opened_and_discarded_is_low_trust():
    assert classify(session((10, "assist_in_view"), (15, "assist_opened"), (30, "draft_discarded"), (35, "typed"), (80, "sent"))) == "trust"


def test_a_draft_that_was_opened_and_then_replaced_by_the_analysts_own_reply_is_low_trust():
    assert classify(session((10, "assist_in_view"), (15, "assist_opened"), (35, "typed"), (80, "sent"))) == "trust"


def test_a_draft_that_never_came_into_view_is_poor_placement():
    assert classify(session((5, "evidence_clicked"), (12, "typed"), (70, "sent"))) == "placement"


def test_a_draft_that_came_into_view_after_the_analyst_started_typing_is_poor_placement():
    assert classify(session((8, "typed"), (41, "assist_in_view"), (97, "sent"))) == "placement"


def test_a_draft_in_view_before_typing_and_never_opened_is_low_trust_because_the_analyst_saw_it_and_passed():
    assert classify(session((10, "assist_in_view"), (20, "typed"), (90, "sent"))) == "trust"
