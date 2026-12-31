"""Tests for approvals (module 11): the rule that decides whether an approval covers a request, and who may approve.

Run them with:  uv run pytest app/tests/test_approval.py
The first group needs nothing running. The second needs the lab database (make db-up) and uses throw-away tables.
All data is synthetic.
"""
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.actions import approvals
from app.connector import store as ticket_store
from app.errors import AppError
from app.identity import actor_named
from app.settings import Settings

from .conftest import temp_db

NOW = datetime(2026, 11, 2, 10, 0, tzinfo=timezone.utc)
BODY = "Customer confirmed the export works with a date range of 90 days."
HASH = approvals.argument_hash("TKT-48213", BODY)


def approval(**changes) -> dict:
    row = {"approval_id": "apr-7", "actor": "tomas", "tenant": "corvane", "action": "add_note", "ticket_id": "TKT-48213",
           "argument_hash": HASH, "status": "approved", "approved_by": "anjali", "requested_at": NOW - timedelta(minutes=5),
           "expires_at": NOW + timedelta(minutes=10), "used_at": None}
    return {**row, **changes}


def refusal(row, actor="tomas", ticket_id="TKT-48213", argument_hash=HASH) -> AppError:
    with pytest.raises(AppError) as e:
        approvals.check(row, actor, "add_note", ticket_id, argument_hash, NOW)
    return e.value


# --- the rule ----------------------------------------------------------------------------------------------

def test_check_an_approved_unexpired_approval_for_this_exact_request_is_accepted():
    assert approvals.check(approval(), "tomas", "add_note", "TKT-48213", HASH, NOW) is None


def test_check_no_approval_is_approval_required():
    e = refusal(None)
    assert (e.status, e.code) == (403, "approval_required")


def test_check_an_approval_nobody_approved_yet_is_invalid():
    e = refusal(approval(status="pending", approved_by=None))
    assert e.code == "approval_invalid" and "pending" in e.message


def test_check_a_used_approval_is_invalid():
    e = refusal(approval(status="used", used_at=NOW - timedelta(minutes=1)))
    assert e.code == "approval_invalid" and "used" in e.message


def test_check_an_approval_is_invalid_from_the_moment_it_expires():
    e = refusal(approval(expires_at=NOW))
    assert e.code == "approval_invalid" and "expired at 2026-11-02T10:00:00Z" in e.message


def test_check_an_approval_given_to_someone_else_is_invalid():
    e = refusal(approval(), actor="kenji")
    assert e.code == "approval_invalid" and "tomas" in e.message and "kenji" in e.message


def test_check_an_approval_for_another_ticket_is_invalid():
    e = refusal(approval(), ticket_id="TKT-48590", argument_hash=approvals.argument_hash("TKT-48590", BODY))
    assert e.code == "approval_invalid" and "TKT-48213" in e.message


def test_check_an_approval_for_a_different_text_is_invalid():
    e = refusal(approval(), argument_hash=approvals.argument_hash("TKT-48213", BODY + " Refund approved."))
    assert e.code == "approval_invalid" and "different note text" in e.message


def test_the_fingerprint_changes_with_the_text_and_with_the_ticket_and_with_nothing_else():
    assert approvals.argument_hash("TKT-48213", BODY) == HASH
    assert approvals.argument_hash("TKT-48213", BODY + " ") != HASH and approvals.argument_hash("TKT-48214", BODY) != HASH


# --- asking and approving, with the lab database -----------------------------------------------------------

def database_is_up() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 5460), timeout=0.4):
            return True
    except OSError:
        return False


@pytest.fixture
def db():
    if not database_is_up():
        pytest.skip("the lab database is not running (make db-up)")
    conn = temp_db()
    conn.execute((Path(approvals.__file__).with_name("schema.sql")).read_text(encoding="utf-8"))
    conn.commit()
    yield conn
    conn.close()


TOMAS, ANJALI, KENJI = actor_named("tomas"), actor_named("anjali"), actor_named("kenji")


def test_a_request_starts_pending_and_expires_after_the_time_allowed(db):
    made = approvals.request(db, TOMAS, "add_note", "TKT-48213", BODY, NOW, ttl_seconds=900)
    assert (made["approval_id"], made["status"], made["actor"], made["argument_hash"]) == ("apr-1", "pending", "tomas", HASH)
    assert made["expires_at"] == NOW + timedelta(minutes=15)


def test_only_a_support_lead_can_approve(db):
    made = approvals.request(db, TOMAS, "add_note", "TKT-48213", BODY, NOW)
    for who in (TOMAS, KENJI):
        with pytest.raises(AppError) as e:
            approvals.approve(db, who, made["approval_id"], NOW)
        assert (e.value.status, e.value.code) == (403, "permission_denied")
    assert approvals.approve(db, ANJALI, made["approval_id"], NOW)["status"] == "approved"


def test_nobody_approves_their_own_request(db):
    made = approvals.request(db, ANJALI, "add_note", "TKT-48213", BODY, NOW)
    with pytest.raises(AppError) as e:
        approvals.approve(db, ANJALI, made["approval_id"], NOW)
    assert e.value.code == "permission_denied"


def test_a_request_that_ran_out_of_time_cannot_be_approved(db):
    made = approvals.request(db, TOMAS, "add_note", "TKT-48213", BODY, NOW, ttl_seconds=60)
    with pytest.raises(AppError) as e:
        approvals.approve(db, ANJALI, made["approval_id"], NOW + timedelta(seconds=61))
    assert e.value.code == "approval_invalid" and "expired" in e.value.message


def test_an_approval_can_be_taken_once(db):
    made = approvals.request(db, TOMAS, "add_note", "TKT-48213", BODY, NOW)
    approvals.approve(db, ANJALI, made["approval_id"], NOW)
    assert approvals.take(db, made["approval_id"], NOW) is True and approvals.take(db, made["approval_id"], NOW) is False
    assert approvals.get(db, made["approval_id"])["status"] == "used"


def test_the_stale_approval_of_the_lab_reads_as_expired(db):
    approvals.seed_stale(db)
    stale = approvals.get(db, "apr-1")
    assert stale["status"] == "approved" and approvals.status_now(stale, NOW) == "expired"
    assert stale["argument_hash"] == approvals.argument_hash("TKT-48377", approvals.STALE["body"])
