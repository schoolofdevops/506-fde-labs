"""Tests for the ticket connector. Run them with:  uv run pytest app/tests/test_connector.py

The source tests use a fake ticketing system inside the test, so they need nothing running. The store tests
need the lab database (make db-up) and use throw-away tables, so they never touch your data; they are skipped
when the database is stopped. All data is synthetic.
"""
import socket

import httpx
import pytest

from app.connector import rules, store
from app.connector.source import SourceUnavailable, TicketSource
from app.connector.sync import run_sync
from app.connector.filelog import FileLog
from app.settings import Settings


def ticket(n: int, modified="2026-10-05T10:00:00Z", status="open") -> dict:
    return {"id": f"TKT-{44000 + n}", "customer": "CUS-1042", "category": "billing", "subject": f"Subject {n}",
            "status": status, "created_at": "2026-10-01T08:00:00Z", "modified_at": modified}


def settings(tmp_path, **kw) -> Settings:
    return Settings(ticketing_base_url="http://ticketing.test", ticketing_api_token="not-a-real-token",
                    log_file=tmp_path / "app.log", **kw)


def fake_ticketing(tickets: list[dict], answers: list[httpx.Response] | None = None):
    """A ticketing system that serves `tickets` by cursor. `answers` are served first, one per request."""
    queue = list(answers or [])
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if queue:
            return queue.pop(0)
        limit = int(request.url.params.get("limit", 20))
        start = int(request.url.params.get("cursor", "c0")[1:])
        end = start + limit
        return httpx.Response(200, json={"items": tickets[start:end], "next_cursor": f"c{end}" if end < len(tickets) else None})

    return httpx.MockTransport(handler), calls


def source(tmp_path, transport, sleeps=None, **kw) -> TicketSource:
    cfg = settings(tmp_path, **kw)
    return TicketSource(cfg, FileLog(cfg.log_file, service="connector"), transport=transport,
                        sleep=(sleeps.append if sleeps is not None else (lambda s: None)))


def too_many(wait="2") -> httpx.Response:
    return httpx.Response(429, headers={"Retry-After": wait}, json={"error": "rate_limited"})


# --- reading pages -------------------------------------------------------------------------------------

def test_pages_reads_every_page_until_there_is_no_next_cursor(tmp_path):
    transport, calls = fake_ticketing([ticket(n) for n in range(60)])
    got = source(tmp_path, transport, page_size=25).read_all()
    assert len(got) == 60
    assert len(calls) == 3


def test_pages_a_short_page_with_a_cursor_is_not_the_last(tmp_path):
    pages = [httpx.Response(200, json={"items": [ticket(n) for n in range(3)], "next_cursor": "c3"}),
             httpx.Response(200, json={"items": [ticket(n) for n in range(3, 5)], "next_cursor": None})]
    transport, _ = fake_ticketing([], answers=pages)
    assert len(source(tmp_path, transport, page_size=25).read_all()) == 5


def test_pages_a_cursor_that_never_ends_stops_after_max_pages(tmp_path):
    forever = httpx.MockTransport(lambda r: httpx.Response(200, json={"items": [ticket(1)], "next_cursor": "c1"}))
    with pytest.raises(SourceUnavailable, match="pages"):
        source(tmp_path, forever, max_pages=5).read_all()


# --- retrying ------------------------------------------------------------------------------------------

def test_retry_waits_as_long_as_retry_after_says(tmp_path):
    transport, calls = fake_ticketing([ticket(n) for n in range(3)], answers=[too_many("2")])
    sleeps = []
    got = source(tmp_path, transport, sleeps).read_all()
    assert len(got) == 3
    assert sleeps == [2.0]
    assert len(calls) == 2


def test_retry_gives_up_after_three_retries(tmp_path):
    transport, calls = fake_ticketing([], answers=[too_many("1") for _ in range(10)])
    sleeps = []
    with pytest.raises(SourceUnavailable, match="429"):
        source(tmp_path, transport, sleeps).read_all()
    assert len(calls) == 4  # the first try and three retries
    assert sleeps == [1.0, 1.0, 1.0]


def test_retry_never_waits_longer_than_the_cap(tmp_path):
    transport, _ = fake_ticketing([ticket(1)], answers=[too_many("3600")])
    sleeps = []
    source(tmp_path, transport, sleeps, retry_wait_cap_seconds=10.0).read_all()
    assert sleeps == [10.0]


def test_retry_without_retry_after_backs_off_and_doubles(tmp_path):
    transport, _ = fake_ticketing([ticket(1)], answers=[httpx.Response(429), httpx.Response(503)])
    sleeps = []
    source(tmp_path, transport, sleeps, retry_backoff_seconds=0.5).read_all()
    assert sleeps == [0.5, 1.0]


def test_retry_a_404_is_not_retried(tmp_path):
    transport, calls = fake_ticketing([], answers=[httpx.Response(404)])
    with pytest.raises(SourceUnavailable):
        source(tmp_path, transport).read_all()
    assert len(calls) == 1


# --- the rules -----------------------------------------------------------------------------------------

def test_a_status_outside_the_five_is_quarantined_with_its_reason():
    good, bad = rules.validate([ticket(1), ticket(2, status="escalated")])
    assert [r["id"] for r in good] == ["TKT-44001"]
    assert [(r["id"], reason) for r, reason, _ in bad] == [("TKT-44002", "invalid_status")]


def test_a_record_without_modified_at_is_quarantined_as_missing_a_field():
    rec = ticket(1)
    del rec["modified_at"]
    _, bad = rules.validate([rec])
    assert bad[0][1] == "missing_field" and "modified_at" in bad[0][2]


def test_conflict_two_copies_with_the_same_modified_at_and_different_content():
    a, b = ticket(1, status="open"), ticket(1, status="resolved")
    clean, conflicting = rules.split_conflicts([ticket(2), a, b])
    assert [r["id"] for r in clean] == ["TKT-44002"]
    assert conflicting == [a, b]


def test_conflict_identical_copies_and_a_newer_copy_are_not_conflicts():
    same = ticket(1)
    newer = ticket(1, modified="2026-10-06T10:00:00Z", status="closed")
    clean, conflicting = rules.split_conflicts([same, dict(same), newer])
    assert conflicting == [] and len(clean) == 3


# --- the store (needs the lab database; throw-away tables) ---------------------------------------------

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
    conn = store.connect(Settings.db_dsn, schema="pg_temp")  # temporary tables: gone when the connection closes
    store.migrate(conn)
    yield conn
    conn.close()


def test_upsert_the_same_ticket_twice_is_stored_once(db):
    assert store.save_ticket(db, ticket(1), "run-a") == "inserted"
    assert store.save_ticket(db, ticket(1), "run-b") == "skipped"
    assert store.count_tickets(db) == 1


def test_upsert_a_changed_ticket_is_updated_in_place_and_an_older_copy_is_ignored(db):
    store.save_ticket(db, ticket(1, status="open"), "run-a")
    assert store.save_ticket(db, ticket(1, modified="2026-10-06T10:00:00Z", status="closed"), "run-b") == "updated"
    assert store.save_ticket(db, ticket(1, modified="2026-10-05T10:00:00Z", status="open"), "run-c") == "skipped"
    assert db.execute("SELECT status FROM synced_tickets").fetchall() == [("closed",)]


def test_a_full_run_balances_and_a_second_run_changes_nothing(db, tmp_path):
    tickets = [ticket(n) for n in range(60)]
    transport, _ = fake_ticketing(tickets)
    log = FileLog(tmp_path / "app.log", service="connector")
    first = run_sync(source(tmp_path, transport, page_size=25), db, log, full=True)
    assert (first["source_count"], first["inserted"], first["updated"], first["skipped_duplicate"], first["quarantined"]) == (60, 60, 0, 0, 0)
    assert first["balanced"] is True and first["run_id"].startswith("run-") and first["finished_at"].endswith("Z")
    second = run_sync(source(tmp_path, transport, page_size=25), db, log, full=True)
    assert (second["inserted"], second["updated"], second["skipped_duplicate"]) == (0, 0, 60)
    assert store.count_tickets(db) == 60


def test_an_incremental_run_starts_at_the_saved_position_and_reads_the_boundary_again(db, tmp_path):
    tickets = [ticket(n, modified=f"2026-10-{5 + n:02d}T10:00:00Z") for n in range(5)]
    transport, _ = fake_ticketing(tickets)
    log = FileLog(tmp_path / "app.log", service="connector")
    run_sync(source(tmp_path, transport), db, log, full=True)
    assert store.get_position(db) == "2026-10-09T10:00:00Z"
    again = run_sync(source(tmp_path, transport), db, log)
    assert again["since"] == "2026-10-09T10:00:00Z" and again["mode"] == "incremental"


def test_conflict_copies_are_held_back_and_the_numbers_still_add_up(db, tmp_path):
    tickets = [ticket(n) for n in range(10)] + [ticket(3, status="resolved"), ticket(9)]
    transport, _ = fake_ticketing(tickets)
    log = FileLog(tmp_path / "app.log", service="connector")
    rep = run_sync(source(tmp_path, transport), db, log, full=True)
    assert rep["source_count"] == 12 and rep["quarantined"] == 2 and rep["by_reason"] == {"conflicting_copies": 2}
    assert rep["synced"] == 9 and rep["skipped_duplicate"] == 1 and rep["balanced"] is True
    assert db.execute("SELECT count(*) FROM synced_tickets WHERE ticket_id = 'TKT-44003'").fetchone() == (0,)
    assert {r["ticket_id"] for r in store.quarantined(db)} == {"TKT-44003"}


def test_a_failed_read_writes_nothing(db, tmp_path):
    transport, _ = fake_ticketing([], answers=[httpx.Response(500)])
    with pytest.raises(SourceUnavailable):
        run_sync(source(tmp_path, transport), db, FileLog(tmp_path / "app.log"), full=True)
    assert store.count_tickets(db) == 0 and store.get_position(db) is None


def test_the_report_has_the_contract_fields(db, tmp_path):
    transport, _ = fake_ticketing([ticket(n) for n in range(3)])
    rep = run_sync(source(tmp_path, transport), db, FileLog(tmp_path / "app.log"), full=True)
    for name in ("source_count", "synced", "skipped_duplicate", "quarantined", "by_reason", "run_id", "finished_at"):
        assert name in rep
    assert store.last_report(db)["run_id"] == rep["run_id"]


def test_a_schema_change_is_reported_and_every_record_is_quarantined(db, tmp_path):
    renamed = [{("updated_at" if k == "modified_at" else k): v for k, v in ticket(n).items()} for n in range(4)]
    transport, _ = fake_ticketing(renamed)
    rep = run_sync(source(tmp_path, transport), db, FileLog(tmp_path / "app.log"), full=True)
    assert rep["schema"] == {"missing": ["modified_at"], "new": ["updated_at"]}
    assert rep["quarantined"] == 4 and rep["by_reason"] == {"missing_field": 4} and store.count_tickets(db) == 0
