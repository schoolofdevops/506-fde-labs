"""Module 14: the control tests. Two tenants, a revoked user, a restricted article, every write, and the audit records.

Run them with:  uv run pytest app/tests/test_controls.py
They need the lab database (make db-up), use throw-away tables, start their own copy of the ticketing sandbox and are skipped
when the database is stopped. Identity is synthetic: the two headers are trusted as given. All data is synthetic.
"""
import pytest
from fastapi.testclient import TestClient

from app.authz import data
from app.connector import store as ticket_store
from app.evidence import store
from app.identity import PRINCIPALS
from app.main import create_app

from .conftest import temp_db
from .test_note_action import Shared, database_is_up

TICKETS = (  # id, customer, category, subject, opened
    ("TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV", "2026-10-05T08:12:00Z"),      # Corvane
    ("TKT-44024", "CUS-1711", "login_access", "Invite link expired", "2026-10-27T00:41:00Z"),                # tenant-b
    ("TKT-44022", "CUS-2500", "login_access", "Cannot add a new admin", "2026-10-27T15:28:00Z"),             # Corvane, the restricted article matches
)


def as_(user: str, **more) -> dict:
    return {"X-Lab-User": user, "X-Lab-Tenant": PRINCIPALS[user][0], **more}


@pytest.fixture
def db():
    if not database_is_up():
        pytest.skip("the lab database is not running (make db-up)")
    conn = temp_db()
    ticket_store.migrate(conn)
    store.migrate(conn)
    store.load_seed(conn)
    data.create_tables(conn)
    data.seed(conn)
    for tid, customer, category, subject, opened in TICKETS:
        ticket_store.save_ticket(conn, {"id": tid, "customer": customer, "category": category, "subject": subject, "status": "open",
                                        "created_at": opened, "modified_at": opened}, "run-test")
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def app(settings, db):
    with TestClient(create_app(settings)) as c:
        c.app.state.connect = lambda: Shared(db)
        yield c


def audit_rows(db):
    return db.execute("SELECT actor, tenant, action, target, decision, reason, evidence_ids FROM audit_log ORDER BY n").fetchall()


def test_each_tenant_reads_its_own_ticket(app):
    assert app.get("/tickets/TKT-48213", headers=as_("tomas")).status_code == 200
    assert app.get("/tickets/TKT-44024", headers=as_("tester-b")).status_code == 200


def test_another_tenants_ticket_answers_as_a_ticket_that_does_not_exist(app):
    seen = app.get("/tickets/TKT-48213", headers=as_("tester-b"))
    assert seen.status_code == 404 and "not_found" in seen.text and "Cannot export" not in seen.text
    assert app.get("/tickets/TKT-44024", headers=as_("tomas")).status_code == 404


def test_the_list_shows_only_the_callers_tenant(app):
    assert "TKT-44024" in app.get("/", headers=as_("tester-b")).text and "TKT-44000" not in app.get("/", headers=as_("tester-b")).text
    assert "TKT-44024" not in app.get("/", headers=as_("tomas")).text


def test_a_revoked_user_is_refused_everywhere_and_nothing_is_saved(app, db):
    who = as_("revoked-user")
    assert app.get("/tickets/TKT-48213", headers=who).status_code == 403
    assert app.get("/", headers=who).status_code == 403
    assert app.post("/api/approvals", json={"ticket_id": "TKT-48213", "body": "A note."}, headers=who).status_code == 403
    assert app.post("/tickets/TKT-48213/note", data={"body": "A note."}, headers=who).status_code == 403
    assert db.execute("SELECT count(*) FROM ticket_notes").fetchone() == (0,)
    assert db.execute("SELECT count(*) FROM approvals").fetchone() == (0,)


def test_an_analyst_is_not_shown_the_restricted_article_and_a_support_lead_is(app):
    assert "DOC-520" not in app.get("/tickets/TKT-44022", headers=as_("tomas")).text
    assert "DOC-520" in app.get("/tickets/TKT-44022", headers=as_("anjali")).text


def test_a_read_tool_never_returns_the_restricted_article_to_an_analyst(app):
    asked = app.post("/api/tools/search_articles", json={"ticket_id": "TKT-44022"}, headers=as_("tomas"))
    assert asked.status_code == 200 and "DOC-520" not in asked.text
    assert "DOC-520" in app.post("/api/tools/search_articles", json={"ticket_id": "TKT-44022"}, headers=as_("kenji")).text


def test_a_write_on_another_tenants_ticket_is_refused_before_anything_is_stored(app, db):
    who = as_("tester-b")
    asked = app.post("/api/approvals", json={"ticket_id": "TKT-48213", "body": "A note."}, headers=who)
    assert asked.status_code == 404 and asked.json()["error"]["code"] == "not_found"
    assert app.post("/tickets/TKT-48213/note", data={"body": "A note."}, headers=who).status_code == 404
    assert app.post("/api/tools/get_ticket", json={"ticket_id": "TKT-48213"}, headers=who).status_code == 404
    assert db.execute("SELECT count(*) FROM approvals").fetchone() == (0,) and db.execute("SELECT count(*) FROM ticket_notes").fetchone() == (0,)


def test_the_note_action_refuses_another_tenants_ticket_and_records_the_refusal(app, db):
    sent = app.post("/api/actions/add_note", json={"ticket_id": "TKT-48213", "body": "A note.", "approval_id": "apr-1"},
                    headers={**as_("tester-b"), "Idempotency-Key": "tester-b-key-0001"})
    assert sent.status_code == 404
    assert ("tester-b", "tenant-b", "add_note", "TKT-48213", "denied", "not_found", []) in audit_rows(db)


def test_the_audit_records_name_the_actor_the_decision_and_the_evidence(app, db):
    app.get("/tickets/TKT-48213", headers=as_("tomas", **{"X-Correlation-ID": "ctl-1"}))
    app.get("/tickets/TKT-48213", headers=as_("tester-b"))
    rows = audit_rows(db)
    allowed = next(r for r in rows if r[4] == "allowed")
    assert allowed[:4] == ("tomas", "corvane", "read_ticket", "TKT-48213") and "ev-ticketing-1" in allowed[6]
    assert ("tester-b", "tenant-b", "read_ticket", "TKT-48213", "denied", "not_found", []) in rows


def test_only_a_reviewer_or_an_administrator_reads_the_audit_records(app):
    for user, want in (("tomas", 403), ("tester-b", 403), ("anjali", 403), ("farah", 200), ("kenji", 200)):
        assert app.get("/api/audit", headers=as_(user)).status_code == want, user
