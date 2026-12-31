"""The rule that sorts one ticket session. A pure function: no database, no page and no clock, so a test can run with nothing started.

Two different reasons leave the same trace in the application's own counts (the draft was not used). They leave different traces in
a recorded session, and they call for different next steps, so the report sorts every session with this rule.

used          the draft was offered, the analyst opened it and sent it with at most REWRITE_PCT percent of its words changed
trust         the draft was offered and the analyst saw it, then did not use it: opened it and discarded it, rewrote more than
              REWRITE_PCT percent, opened it and wrote their own reply, or had it in view before typing and never opened it
placement     the draft was offered and never opened, and it was never in view, or it came into view only after the analyst had
              started typing (the assist sat where the analyst was not looking)
not_eligible  the page offered no draft, so the assist could not have helped with this ticket
"""
from __future__ import annotations

REWRITE_PCT = 50   # a draft with more than this share of its words changed counts as not used; exactly this share is used


def classify(events: list[dict]) -> str:
    """Sort one session into used, trust, placement or not_eligible.

    `events` are the session's events in order. Each is a dict with `event` and `t_s` (seconds since the ticket was opened) and, for
    some, more keys. The first event is `opened`; its `draft_offered` is True when the page offered a draft. The others you will
    meet: `assist_in_view` (the assist came into view), `assist_opened` (the analyst opened the draft), `typed` (the first
    keystroke in the reply), `draft_used` (the analyst sent the draft; `edit_pct` is the share of its words changed, 0 to 100),
    `draft_discarded`, `evidence_clicked` and `sent`.

    1. No draft offered (or no events): not_eligible.
    2. The draft was never opened (no `assist_opened`): placement when there is no `assist_in_view`, or when `typed` came strictly
       before `assist_in_view`; otherwise trust (the analyst saw it and passed).
    3. The draft was opened: trust when it was discarded, when there is no `draft_used`, or when `edit_pct` is over REWRITE_PCT;
       otherwise used.
    """
    if not events or not events[0].get("draft_offered"):
        return "not_eligible"
    names = [e["event"] for e in events]
    if "assist_opened" not in names:
        seen = [e["t_s"] for e in events if e["event"] == "assist_in_view"]
        typed = [e["t_s"] for e in events if e["event"] == "typed"]
        if not seen or (typed and min(typed) < min(seen)):
            return "placement"
        return "trust"
    used = [e for e in events if e["event"] == "draft_used"]
    if "draft_discarded" in names or not used or used[0]["edit_pct"] > REWRITE_PCT:
        return "trust"
    return "used"
