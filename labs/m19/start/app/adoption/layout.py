"""The order of the blocks on the ticket page, and what changing it would do to a recorded session. Pure functions: no database,
no page and no clock, so the page and the replay ask the same code and cannot disagree.

The ticket page has four blocks. `ticket` is the header and the history table, `evidence` is the evidence panel, `note` is the box an
analyst types in and `assist` is the classification and the draft. The setting ASSIST_PLACEMENT picks one of two orders.
"""
from __future__ import annotations

BLOCKS = ("ticket", "evidence", "note", "assist")
ORDERS = {
    "after_note": ("ticket", "evidence", "note", "assist"),    # the page as it was: the assist is below the box analysts type in
    "before_note": ("ticket", "evidence", "assist", "note"),   # the change under test: the assist is above that box
}
DEFAULT = "after_note"
RECORDED = "after_note"   # the layout the observer saw
MARKERS = {"ticket": "<h1>", "evidence": "<h2>Evidence</h2>", "note": "<h2>Note</h2>", "assist": 'id="assist"'}


def order(placement: str) -> tuple[str, ...]:
    """The blocks, top to bottom. A name nobody defined gives the default order, so a typing mistake never moves anything."""
    return ORDERS.get(placement, ORDERS[DEFAULT])


def compose(placement: str, blocks: dict[str, str]) -> str:
    """The page body: the blocks joined in the order `placement` names. A missing block is an empty string."""
    return "".join(blocks.get(name, "") for name in order(placement))


def first_time(events: list[dict], name: str) -> int | None:
    """The seconds (from the moment the ticket was opened) of the first event called `name`, or None."""
    times = [e["t_s"] for e in events if e["event"] == name]
    return min(times) if times else None


def reached(events: list[dict]) -> str:
    """The lowest block the analyst scrolled to, as the observer wrote it on the `sent` event. `note` when it was not written."""
    for e in events:
        if e["event"] == "sent" and e.get("reached") in BLOCKS:
            return e["reached"]
    return "note"


def view_timing(events: list[dict]) -> str:
    """What the recorded session shows about the assist and the first keystroke: `before`, `after` or `never`.

    before  the assist came into view, and either the analyst never typed or typed later
    after   the assist came into view only after the analyst had started typing
    never   the assist never came into view
    """
    seen, typed = first_time(events, "assist_in_view"), first_time(events, "typed")
    if seen is None:
        return "never"
    return "after" if typed is not None and typed < seen else "before"


def in_view_before_typing(events: list[dict], placement: str = RECORDED) -> bool:
    """Was the assist in front of the analyst before the first keystroke, with the blocks in the order `placement` names?

    In the layout the observer saw, the answer is what was recorded. In another layout it is a replay, and it rests on three stated
    assumptions: the blocks are about the same height, so an analyst who scrolled as far as the n-th block had the first n blocks of
    the new order in view; an analyst who reaches the note box has passed every block above it; and being in view is not being opened.
    """
    if placement == RECORDED:
        return view_timing(events) == "before"
    new, seen = order(placement), order(RECORDED)
    if new.index("assist") > seen.index(reached(events)):
        return False
    typed = first_time(events, "typed") is not None
    return not typed or new.index("assist") < new.index("note")


def live_blocks(html: str) -> list[str]:
    """The blocks that are on a rendered ticket page, top to bottom, found by their headings."""
    found = [(html.find(m), name) for name, m in MARKERS.items() if m in html]
    return [name for _, name in sorted(found)]
