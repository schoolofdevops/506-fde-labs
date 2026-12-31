"""The order of the blocks on the ticket page and what a replay can say about it (module 18). Pure: nothing is running."""
from app.adoption import layout


def ev(*events):
    return [{"t_s": e[0], "event": e[1], **(e[2] if len(e) > 2 else {})} for e in events]


BLOCKS = {"ticket": "T", "evidence": "E", "note": "N", "assist": "A"}


def test_the_default_order_is_the_page_as_it_was_with_the_assist_last():
    assert layout.compose("after_note", BLOCKS) == "TENA"
    assert layout.compose("nonsense", BLOCKS) == "TENA"   # a typing mistake never moves anything


def test_before_note_puts_the_assist_above_the_note_box():
    assert layout.compose("before_note", BLOCKS) == "TEAN"


def test_a_missing_block_is_an_empty_string():
    assert layout.compose("before_note", {"ticket": "T", "evidence": "E", "note": "N"}) == "TEN"


def test_the_live_blocks_are_found_by_their_headings_in_page_order():
    html = '<h1>TKT-1</h1><h2>Evidence</h2><section id="assist"></section><h2>Note</h2>'
    assert layout.live_blocks(html) == ["ticket", "evidence", "assist", "note"]


def test_as_recorded_the_answer_is_what_the_observer_wrote():
    seen_first = ev((0, "opened"), (12, "assist_in_view"), (52, "typed"))
    seen_late = ev((0, "opened"), (8, "typed"), (41, "assist_in_view"))
    never = ev((0, "opened"), (12, "typed"))
    assert [layout.in_view_before_typing(e) for e in (seen_first, seen_late, never)] == [True, False, False]
    assert [layout.view_timing(e) for e in (seen_first, seen_late, never)] == ["before", "after", "never"]


def test_in_the_replay_an_analyst_who_scrolled_to_the_note_box_has_the_assist_in_view_when_it_is_above_the_box():
    never = ev((0, "opened"), (12, "typed"), (70, "sent", {"reached": "note"}))
    assert layout.in_view_before_typing(never, "before_note") is True
    assert layout.in_view_before_typing(never, "after_note") is False


def test_in_the_replay_an_analyst_who_only_read_the_top_of_the_page_does_not_gain_the_assist():
    top = ev((0, "opened"), (30, "sent", {"reached": "evidence"}))
    assert layout.in_view_before_typing(top, "before_note") is False


def test_the_reached_block_defaults_to_the_note_box():
    assert layout.reached(ev((0, "opened"), (9, "sent"))) == "note"
    assert layout.reached(ev((0, "opened"), (9, "sent", {"reached": "assist"}))) == "assist"
