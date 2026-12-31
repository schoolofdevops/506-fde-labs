"""Tests for the optional section of module 11: the ticketing sandbox stores a note and the answer is lost.

Run them with:  uv run pytest app/tests/test_lost_answer.py
They need the lab database (make db-up). All data is synthetic.
"""
import httpx

from app.actions import approvals

from .test_note_action import BODY, KEY, T, api, approved, as_user, db, refusal, sandbox_notes, source  # noqa: F401


def test_a_lost_answer_is_reported_as_unknown_and_the_approval_stays_usable(as_user, db, ticketing_url):  # noqa: F811
    apr = approved(as_user)
    httpx.post(f"{ticketing_url}/_lab/fault", json={"fault": "drop_next_response"})
    e = refusal(lambda: as_user("tomas").add_note(T, BODY, apr, KEY))
    assert (e.status, e.code) == (502, "source_unavailable") and "may or may not" in e.message
    assert approvals.get(db, apr)["status"] == "approved" and len(sandbox_notes(ticketing_url)) == 1
    assert [(r["decision"], r["reason"]) for r in as_user("farah").audit(T)][-1] == ("failed", "source_unavailable")


def test_the_retry_after_a_lost_answer_finds_the_note_and_does_not_write_a_second_one(as_user, db, ticketing_url):  # noqa: F811
    apr = approved(as_user)
    httpx.post(f"{ticketing_url}/_lab/fault", json={"fault": "drop_next_response"})
    refusal(lambda: as_user("tomas").add_note(T, BODY, apr, KEY))
    result = as_user("tomas").add_note(T, BODY, apr, KEY)
    assert (result["note_id"], result["replayed"]) == ("NOTE-0001", False)
    assert len(sandbox_notes(ticketing_url)) == 1 and approvals.get(db, apr)["status"] == "used"
