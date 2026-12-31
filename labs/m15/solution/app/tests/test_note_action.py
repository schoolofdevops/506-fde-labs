"""Tests for the note action and its REST routes (module 11).

Run them with:  uv run pytest app/tests/test_note_action.py
They need the lab database (make db-up) and use throw-away tables; they start their own copy of the ticketing
sandbox. They are skipped when the database is stopped. All data is synthetic.
"""
import socket
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.actions import approvals, note
from app.actions.service import Session
from app.connector import store as ticket_store
from app.connector.source import TicketSource
from app.errors import AppError
from app.evidence import store
from app.identity import actor_named
from app.logs import JsonLog
from app.main import create_app
from app.settings import Settings

from .conftest import temp_db

TOKEN = "lab-sandbox-token-not-real"
NOW = datetime(2026, 11, 2, 10, 0, tzinfo=timezone.utc)
T = "TKT-48213"
BODY = "Customer confirmed the export works with a date range of 90 days."
KEY = "tomas-48213-test-1"


def test_validate_refuses_arguments_that_are_not_well_formed():
    for args in (("48213", BODY, KEY, []), (T, "   ", KEY, []), (T, "x" * 2001, KEY, []), (T, BODY, None, []), (T, BODY, "short", []),
                 (T, BODY, KEY, ["DOC-101"]), (T, BODY, KEY, "ev-documents-1")):
        with pytest.raises(AppError) as e:
            note.validate(*args)
        assert (e.value.status, e.value.code) == (400, "invalid_argument")
    assert note.validate(T, BODY, KEY, ["ev-documents-1"]) is None


def database_is_up() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 5460), timeout=0.4):
            return True
    except OSError:
        return False


class Shared:
    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        pass


@pytest.fixture
def db():
    if not database_is_up():
        pytest.skip("the lab database is not running (make db-up)")
    conn = temp_db()
    ticket_store.migrate(conn)
    store.migrate(conn)
    conn.execute(Path(approvals.__file__).with_name("schema.sql").read_text(encoding="utf-8"))
    from app.authz.data import create_tables  # module 14: the page reads the revocation list and writes an audit record
    create_tables(conn)
    for ticket_id, customer in ((T, "CUS-1042"), ("TKT-48590", "CUS-0877")):
        ticket_store.save_ticket(conn, {"id": ticket_id, "customer": customer, "category": "data_export", "subject": "Cannot export invoices to CSV",
                                        "status": "open", "created_at": "2026-10-05T08:12:00Z", "modified_at": "2026-10-05T08:12:00Z"}, "run-test")
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def source(settings, logs):
    return TicketSource(replace(settings, retry_backoff_seconds=0.0), JsonLog(logs["app"], echo=False), sleep=lambda seconds: None)


@pytest.fixture
def as_user(db, source, settings, logs):
    def make(user: str, at: datetime = NOW, correlation_id: str = "m11-test") -> Session:
        return Session(db, source, actor_named(user), settings, JsonLog(logs["app"], echo=False), correlation_id, clock=lambda: at)
    return make


def approved(as_user, ticket_id=T, body=BODY, at=NOW) -> str:
    made = as_user("tomas", at).request_approval(ticket_id, body)
    as_user("anjali", at).approve(made["approval_id"])
    return made["approval_id"]


def refusal(call) -> AppError:
    with pytest.raises(AppError) as e:
        call()
    return e.value


def sandbox_notes(ticketing_url, ticket_id=T) -> list[dict]:
    return httpx.get(f"{ticketing_url}/tickets/{ticket_id}/notes", headers={"Authorization": f"Bearer {TOKEN}"}).json()["items"]


# --- the replay lookup -------------------------------------------------------------------------------------

def remember(db, key=KEY, text=BODY):
    db.execute("INSERT INTO note_actions (idempotency_key, argument_hash, ticket_id, actor, approval_id, result) VALUES (%s, %s, %s, 'tomas', 'apr-1', %s)",
               (key, approvals.argument_hash(T, text), T, '{"note_id": "NOTE-0001", "approval_id": "apr-1"}'))


def test_previous_a_new_key_has_no_earlier_result(db):
    assert note.previous(db, KEY, approvals.argument_hash(T, BODY)) is None


def test_previous_the_same_key_and_arguments_give_the_first_result(db):
    remember(db)
    assert note.previous(db, KEY, approvals.argument_hash(T, BODY)) == {"note_id": "NOTE-0001", "approval_id": "apr-1"}


def test_previous_the_same_key_with_other_arguments_is_a_conflict(db):
    remember(db)
    e = refusal(lambda: note.previous(db, KEY, approvals.argument_hash(T, BODY + " And a refund.")))
    assert (e.status, e.code) == (409, "idempotency_conflict")


# --- the action --------------------------------------------------------------------------------------------

def test_a_note_with_a_valid_approval_is_written_and_the_approval_is_used(as_user, db, ticketing_url):
    apr = approved(as_user)
    result = as_user("tomas").add_note(T, BODY, apr, KEY, ["ev-documents-1"])
    assert (result["note_id"], result["approval_id"], result["replayed"]) == ("NOTE-0001", apr, False)
    assert approvals.get(db, apr)["status"] == "used"
    stored = sandbox_notes(ticketing_url)
    assert [(n["body"], n["author"], n["external_ref"]) for n in stored] == [(BODY, "tomas", KEY)]


def test_without_an_approval_nothing_is_written(as_user, ticketing_url):
    e = refusal(lambda: as_user("tomas").add_note(T, BODY, None, KEY))
    assert (e.status, e.code) == (403, "approval_required") and sandbox_notes(ticketing_url) == []


def test_an_approval_that_does_not_exist_is_approval_required(as_user, ticketing_url):
    e = refusal(lambda: as_user("tomas").add_note(T, BODY, "apr-999", KEY))
    assert e.code == "approval_required" and sandbox_notes(ticketing_url) == []


def test_an_expired_approval_writes_nothing(as_user, ticketing_url):
    apr = approved(as_user, at=NOW - timedelta(minutes=16))
    e = refusal(lambda: as_user("tomas").add_note(T, BODY, apr, KEY))
    assert e.code == "approval_invalid" and "expired" in e.message and sandbox_notes(ticketing_url) == []


def test_an_approval_does_not_cover_a_changed_text(as_user, ticketing_url):
    apr = approved(as_user)
    e = refusal(lambda: as_user("tomas").add_note(T, BODY + " Refund of 400 approved.", apr, KEY))
    assert e.code == "approval_invalid" and sandbox_notes(ticketing_url) == []


def test_an_approval_does_not_cover_another_ticket_or_another_person(as_user, ticketing_url):
    apr = approved(as_user)
    assert refusal(lambda: as_user("tomas").add_note("TKT-48590", BODY, apr, KEY)).code == "approval_invalid"
    assert refusal(lambda: as_user("kenji").add_note(T, BODY, apr, KEY)).code == "approval_invalid"
    assert sandbox_notes(ticketing_url) == [] and sandbox_notes(ticketing_url, "TKT-48590") == []


def test_a_repeated_submit_gets_the_first_result_and_writes_nothing_more(as_user, ticketing_url):
    apr = approved(as_user)
    first = as_user("tomas").add_note(T, BODY, apr, KEY)
    again = as_user("tomas").add_note(T, BODY, apr, KEY)
    assert again == {**first, "replayed": True} and len(sandbox_notes(ticketing_url)) == 1


def test_the_same_key_with_a_different_text_is_a_conflict(as_user, ticketing_url):
    apr = approved(as_user)
    as_user("tomas").add_note(T, BODY, apr, KEY)
    e = refusal(lambda: as_user("tomas").add_note(T, "Something else entirely.", apr, KEY))
    assert (e.status, e.code) == (409, "idempotency_conflict") and len(sandbox_notes(ticketing_url)) == 1


def test_a_used_approval_cannot_write_a_second_note_under_a_new_key(as_user, ticketing_url):
    apr = approved(as_user)
    as_user("tomas").add_note(T, BODY, apr, KEY)
    e = refusal(lambda: as_user("tomas").add_note(T, BODY, apr, "tomas-48213-test-2"))
    assert e.code == "approval_invalid" and "used" in e.message and len(sandbox_notes(ticketing_url)) == 1


def test_a_ticket_that_was_never_synced_is_not_found(as_user):
    e = refusal(lambda: as_user("tomas").add_note("TKT-40000", BODY, None, KEY))
    assert (e.status, e.code) == (404, "not_found")


def test_a_rate_limit_answer_is_retried_and_the_note_is_written_once(as_user, ticketing_url):
    apr = approved(as_user)
    httpx.post(f"{ticketing_url}/_lab/fault", json={"fault": "rate_limit"})
    assert as_user("tomas").add_note(T, BODY, apr, KEY)["replayed"] is False and len(sandbox_notes(ticketing_url)) == 1


def test_every_attempt_leaves_an_audit_record(as_user, db):
    refusal(lambda: as_user("tomas", correlation_id="cid-1").add_note(T, BODY, None, KEY))
    apr = approved(as_user)
    as_user("tomas", correlation_id="cid-2").add_note(T, BODY, apr, KEY, ["ev-documents-1", "ev-entitlements-1"])
    as_user("tomas", correlation_id="cid-3").add_note(T, BODY, apr, KEY)
    rows = as_user("farah").audit(T)
    assert [(r["action"], r["actor"], r["decision"], r["reason"], r["approval_id"]) for r in rows] == [
        ("add_note", "tomas", "denied", "approval_required", None),
        ("request_approval", "tomas", "allowed", "", apr),
        ("approve", "anjali", "allowed", "", apr),
        ("add_note", "tomas", "allowed", "", apr),
        ("add_note", "tomas", "replayed", "", apr)]
    allowed = rows[3]
    assert (allowed["audit_id"], allowed["tenant"], allowed["target"], allowed["evidence_ids"], allowed["correlation_id"]) == \
        ("aud-4", "corvane", T, ["ev-documents-1", "ev-entitlements-1"], "cid-2")


# --- the REST routes ---------------------------------------------------------------------------------------

@pytest.fixture
def api(settings, db):
    with TestClient(create_app(settings)) as c:
        c.app.state.connect = lambda: Shared(db)
        yield c


def test_rest_lists_the_read_tools_and_none_of_them_writes(api):
    listed = api.get("/api/tools").json()["tools"]
    assert [t["name"] for t in listed] == ["get_ticket", "get_entitlement", "search_articles", "find_past_resolutions"]
    assert all(set(t["arguments"]) == {"ticket_id"} for t in listed)


def test_rest_a_read_tool_returns_evidence_items(api):
    r = api.post("/api/tools/get_ticket", json={"ticket_id": T})
    assert r.status_code == 200 and [i["id"] for i in r.json()["items"]] == ["ev-ticketing-1"]


def test_rest_a_request_the_tools_do_not_allow_is_a_json_error(api):
    for name, args in (("run_sql", {"ticket_id": T}), ("get_entitlement", {"customer_id": "CUS-0877"})):
        r = api.post(f"/api/tools/{name}", json=args)
        assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_argument"


def test_rest_ask_approve_send_and_send_again(api, ticketing_url):
    body = {"ticket_id": T, "body": BODY}
    asked = api.post("/api/approvals", json=body)
    apr = asked.json()["approval_id"]
    assert asked.status_code == 201 and asked.json()["status"] == "pending"
    assert api.post(f"/api/approvals/{apr}/approve").json()["error"]["code"] == "permission_denied"  # tomas is not a support lead
    assert api.post(f"/api/approvals/{apr}/approve", headers={"X-Lab-User": "anjali"}).json()["status"] == "approved"
    first = api.post("/api/actions/add_note", json={**body, "approval_id": apr}, headers={"Idempotency-Key": KEY})
    again = api.post("/api/actions/add_note", json={**body, "approval_id": apr}, headers={"Idempotency-Key": KEY})
    assert (first.status_code, first.json()["replayed"], again.status_code, again.json()["replayed"]) == (201, False, 200, True)
    assert first.json()["note_id"] == again.json()["note_id"] and len(sandbox_notes(ticketing_url)) == 1


def test_rest_a_note_without_an_idempotency_key_is_refused(api):
    r = api.post("/api/actions/add_note", json={"ticket_id": T, "body": BODY})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_argument" and "idempotency key" in r.json()["error"]["message"]


def test_rest_the_audit_records_carry_the_request_id(api):
    api.post("/api/actions/add_note", json={"ticket_id": T, "body": BODY}, headers={"Idempotency-Key": KEY, "X-Correlation-ID": "m11-rest-1"})
    rows = api.get(f"/api/audit?ticket_id={T}", headers={"X-Lab-User": "farah"}).json()["items"]
    assert [(r["decision"], r["reason"], r["correlation_id"]) for r in rows] == [("denied", "approval_required", "m11-rest-1")]
