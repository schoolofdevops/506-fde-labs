"""Tests for the evidence panel (module 9). Run them with:  uv run pytest app/tests/test_evidence.py

The first group (names with `documents`) is the plain lookup rule and needs nothing running. The other groups
need the lab database (make db-up) and use throw-away tables, so they never touch your data; they are skipped
when the database is stopped. All data is synthetic.
"""
import socket
from datetime import date

import psycopg
import pytest

from app.connector import store as ticket_store
from app.evidence import items, lookup, seed, store
from app.settings import Settings

DOCS = seed.DOCUMENTS


def ids(found):
    return [(d["doc_id"], d["version"]) for d in found]


# --- the lookup rule: which articles go with a ticket -----------------------------------------------------

def test_documents_match_by_category_and_the_version_in_force_when_the_ticket_was_opened():
    found = lookup.match_documents(DOCS, "data_export", "Cannot export invoices to CSV", date(2026, 10, 5))
    assert ids(found) == [("DOC-102", 1), ("DOC-101", 2)]  # the policy first, then the runbook; version 3 starts on 2026-10-20


def test_documents_a_later_ticket_gets_the_newer_version():
    found = lookup.match_documents(DOCS, "data_export", "Cannot export invoices to CSV", date(2026, 10, 25))
    assert ("DOC-101", 3) in ids(found)


def test_documents_an_article_that_did_not_exist_yet_is_not_offered():
    assert lookup.match_documents(DOCS, "data_export", "Export job stuck", date(2026, 1, 1)) == []


def test_documents_a_keyword_in_the_subject_finds_an_article_from_another_category():
    found = lookup.match_documents(DOCS, "billing", "Question about overage charge on the invoice", date(2026, 10, 7))
    assert ids(found) == [("DOC-310", 1), ("DOC-311", 1), ("DOC-101", 2)]  # the billing articles first, then the keyword match


def test_documents_keywords_match_whole_words_in_any_case():
    assert ids(lookup.match_documents(DOCS, "how_to", "Where is the INVOICE tool", date(2026, 10, 7))) == [("DOC-101", 2), ("DOC-311", 1)]
    assert lookup.match_documents(DOCS, "how_to", "Reinvoiced twice", date(2026, 10, 7)) == []


def test_documents_a_ticket_with_no_matching_article_gets_an_empty_list():
    assert lookup.match_documents(DOCS, "how_to", "How do I add a custom field", date(2026, 10, 7)) == []


def test_documents_at_most_three_are_offered():
    assert len(lookup.match_documents(DOCS, "data_export", "export csv invoice limit", date(2026, 10, 25))) <= 3


# --- the three lookups together ---------------------------------------------------------------------------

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
    conn = ticket_store.connect(Settings.db_dsn, schema="pg_temp")  # temporary tables: gone when the connection closes
    ticket_store.migrate(conn)
    store.migrate(conn)
    store.load_seed(conn)
    from app.authz.data import create_tables  # module 14: the page reads the revocation list and writes an audit record
    create_tables(conn)
    yield conn
    conn.close()


def synced(db, ticket_id, customer, category, subject, created="2026-10-05T08:12:00Z"):
    ticket_store.save_ticket(db, {"id": ticket_id, "customer": customer, "category": category, "subject": subject,
                                  "status": "closed", "created_at": created, "modified_at": "2026-10-08T13:14:00Z"}, "run-test")
    db.commit()


NOW = "2026-12-24T10:00:00Z"


def test_gather_gives_one_item_per_source_with_every_field(db):
    synced(db, "TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV")
    got = items.gather(db, "TKT-48213", NOW)
    assert got.gaps == []
    assert [i["id"] for i in got.items][:2] == ["ev-ticketing-1", "ev-entitlements-1"]
    for item in got.items:
        assert set(item) == {"id", "source", "ref", "title", "effective_date", "authority", "version", "link", "fetched_at", "detail", "topic"}
        assert item["fetched_at"] == NOW and item["link"].startswith("https://") and ".example.test/" in item["link"]
    assert [(i["source"], i["ref"]) for i in got.items][:2] == [("ticketing", "TKT-48213"), ("entitlements", "CUS-1042")]


def test_gather_documents_come_with_version_authority_and_a_link(db):
    synced(db, "TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV")
    docs = [i for i in items.gather(db, "TKT-48213", NOW).items if i["source"] == "documents"]
    assert [(d["id"], d["ref"], d["version"], d["authority"]) for d in docs] == [
        ("ev-documents-1", "DOC-102", 1, "policy"), ("ev-documents-2", "DOC-101", 2, "runbook")]
    assert docs[1]["link"] == "https://help.example.test/articles/DOC-101?version=2"


def test_gather_a_customer_with_no_entitlement_record_is_a_gap_not_an_error(db):
    synced(db, "TKT-44000", "CUS-1925", "billing", "Need a copy of last month's invoice", created="2026-10-23T08:00:00Z")
    got = items.gather(db, "TKT-44000", NOW)
    assert "entitlements" not in [i["source"] for i in got.items]
    assert len(got.gaps) == 1 and "CUS-1925" in got.gaps[0] and "by hand" in got.gaps[0]


def test_gather_a_ticket_that_was_never_synced_is_one_gap(db):
    got = items.gather(db, "TKT-44001", NOW)
    assert got.items == [] and len(got.gaps) == 1 and "sync" in got.gaps[0]


def test_gather_documents_display_turns_an_item_into_plain_text_fields(db):
    synced(db, "TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV")
    shown = [items.display(i) for i in items.gather(db, "TKT-48213", NOW).items]
    assert all(isinstance(v, str) for s in shown for v in s.values())
    assert shown[0]["authority"] == "system record" and shown[-1]["ref_text"] == "DOC-101 v2"


# --- the stores: notes and usage events -------------------------------------------------------------------

def test_note_saving_twice_keeps_one_row_with_the_latest_text_and_author(db):
    store.save_note(db, "TKT-48213", "first", "tomas", "corvane")
    store.save_note(db, "TKT-48213", "second", "anjali", "corvane")
    got = store.get_note(db, "TKT-48213")
    assert (got["body"], got["updated_by"], got["tenant"]) == ("second", "anjali", "corvane")
    assert db.execute("SELECT count(*) FROM ticket_notes").fetchone() == (1,)


def test_note_for_a_ticket_without_one_is_none(db):
    assert store.get_note(db, "TKT-48213") is None


def test_note_the_seed_can_run_again_without_duplicating(db):
    store.load_seed(db)
    assert db.execute("SELECT count(*) FROM entitlements").fetchone() == (len(seed.ENTITLEMENTS),)
    assert db.execute("SELECT count(*) FROM documents").fetchone() == (len(seed.DOCUMENTS),)


# --- the page ---------------------------------------------------------------------------------------------

class Shared:
    """Hands every request the one test connection and does not close it."""

    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        pass


@pytest.fixture
def page_client(client, db):
    client.app.state.connect = lambda: Shared(db)
    return client


def test_panel_shows_three_sources_each_with_a_source_link(page_client, db):
    synced(db, "TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV")
    r = page_client.get("/tickets/TKT-48213")
    assert r.status_code == 200
    for text in ("ev-ticketing-1", "ev-entitlements-1", "ev-documents-1", "https://ticketing.example.test/tickets/TKT-48213",
                 "https://accounts.example.test/customers/CUS-1042/plan", "https://help.example.test/articles/DOC-101?version=2", "enterprise"):
        assert text in r.text
    assert "<h2>History</h2>" in r.text and "<h2>Evidence</h2>" in r.text and "<h2>Note</h2>" in r.text


def test_panel_says_so_when_the_customer_has_no_entitlement_record(page_client, db):
    synced(db, "TKT-44000", "CUS-1925", "billing", "Need a copy of last month's invoice", created="2026-10-23T08:00:00Z")
    r = page_client.get("/tickets/TKT-44000")
    assert r.status_code == 200 and "No entitlement record for CUS-1925" in r.text


def test_panel_when_the_database_is_down_nobody_is_let_in(page_client):
    def down():
        raise psycopg.OperationalError("connection refused")
    page_client.app.state.connect = down
    r = page_client.get("/tickets/TKT-48213")
    assert r.status_code == 502 and "source_unavailable" in r.text  # module 14: when the access list cannot be read, nobody is let in


def test_panel_the_note_is_saved_with_the_caller_and_shown_again(page_client, db):
    synced(db, "TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV")
    r = page_client.post("/tickets/TKT-48213/note", data={"body": "Enterprise plan, no export limit."}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/tickets/TKT-48213"
    again = page_client.get("/tickets/TKT-48213").text
    assert "Enterprise plan, no export limit." in again and "Last saved by tomas" in again
    page_client.post("/tickets/TKT-48213/note", data={"body": "Checked again."}, headers={"X-Lab-User": "anjali"})
    assert "Last saved by anjali" in page_client.get("/tickets/TKT-48213").text


def test_panel_a_note_is_shown_as_text_never_as_markup(page_client, db):
    synced(db, "TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV")
    page_client.post("/tickets/TKT-48213/note", data={"body": "<script>alert(1)</script>"})
    text = page_client.get("/tickets/TKT-48213").text
    assert "&lt;script&gt;" in text and "<script>" not in text


def test_panel_a_note_that_is_too_long_is_an_invalid_argument(page_client, db):
    synced(db, "TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV")
    r = page_client.post("/tickets/TKT-48213/note", data={"body": "x" * 2001})
    assert r.status_code == 400 and "invalid_argument" in r.text


def test_panel_a_note_for_a_ticket_that_was_never_synced_is_not_found(page_client):
    r = page_client.post("/tickets/TKT-44001/note", data={"body": "hello"})
    assert r.status_code == 404 and "not_found" in r.text


def test_panel_records_an_exposed_event_when_shown_and_a_used_event_when_a_note_is_saved(page_client, db):
    synced(db, "TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV")
    page_client.get("/tickets/TKT-48213")
    page_client.post("/tickets/TKT-48213/note", data={"body": "ok"}, follow_redirects=False)
    rows = db.execute("SELECT ticket_id, actor, event, category FROM usage_events ORDER BY id").fetchall()
    assert rows == [("TKT-48213", "tomas", "exposed", "data_export"), ("TKT-48213", "tomas", "used", "data_export")]
