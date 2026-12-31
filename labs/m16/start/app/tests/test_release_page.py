"""The ticket page under release control (module 15): who is shown the new version, and what stays when it is taken away.

These tests need the lab database (make db-up) and use throw-away tables; they are skipped when it is stopped. They start their own
copy of the model endpoint with the recorded answers that ship with the lab. All data is synthetic.
"""
import socket
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.ai import switches
from app.authz import data
from app.connector import store as ticket_store
from app.evidence import store
from app.identity import PRINCIPALS
from app.main import create_app
from app.release import state
from app.settings import Settings
from mocks.model.testing import running_mock

TICKET = "TKT-48213"


def as_(user):
    return {"X-Lab-User": user, "X-Lab-Tenant": PRINCIPALS[user][0]}


class Shared:
    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        pass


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
    conn = ticket_store.connect(Settings.db_dsn, schema="pg_temp")
    ticket_store.migrate(conn)
    store.migrate(conn)
    store.load_seed(conn)
    switches.migrate(conn)
    data.create_tables(conn)
    data.seed(conn)
    state.migrate(conn)
    ticket_store.save_ticket(conn, {"id": TICKET, "customer": "CUS-1042", "category": "data_export", "subject": "Cannot export invoices to CSV",
                                    "status": "open", "created_at": "2026-10-05T08:12:00Z", "modified_at": "2026-10-05T08:12:00Z"}, "run-test")
    conn.commit()
    yield conn
    conn.close()


def make_page(settings, db, tmp_path, **over):
    with running_mock(log_file=tmp_path / "model.log") as url:
        with TestClient(create_app(replace(settings, generation_enabled=True, model_base_url=url, **over))) as c:
            c.app.state.connect = lambda: Shared(db)
            yield c


@pytest.fixture
def page(settings, db, tmp_path):
    yield from make_page(settings, db, tmp_path, release_control=True)


@pytest.fixture
def page_without_control(settings, db, tmp_path):
    yield from make_page(settings, db, tmp_path, release_control=False)


def get(page, user="tomas"):
    r = page.get(f"/tickets/{TICKET}", headers=as_(user))
    assert r.status_code == 200
    return r.text


def test_without_release_control_the_page_behaves_as_it_did_before_this_module(page_without_control, db):
    text = get(page_without_control)
    assert "<h2>Evidence</h2>" in text and 'id="assist"' in text
    assert state.recent_runs(db, 10) == []


def test_in_replay_the_page_is_the_current_version_and_nothing_is_run(page, db):
    text = get(page)
    assert "<h2>Evidence</h2>" in text and 'id="assist"' not in text
    assert state.recent_runs(db, 10) == []


def test_in_shadow_the_person_sees_the_current_page_and_the_new_answer_is_stored(page, db):
    state.set_stage(db, "shadow", "kenji")
    text = get(page)
    assert "<h2>Evidence</h2>" in text and 'id="assist"' not in text and "Use as is" not in text
    runs = state.recent_runs(db, 10)
    assert len(runs) == 1
    assert (runs[0]["mode"], runs[0]["stage"], runs[0]["actor"], runs[0]["ticket_id"]) == ("shadow", "shadow", "tomas", TICKET)
    assert runs[0]["decision"] == "draft" and runs[0]["source"] == "recording" and runs[0]["calls"] == 2 and runs[0]["elapsed_ms"] >= 0


def test_in_shadow_a_new_version_that_breaks_cannot_break_the_page(page, db):
    state.set_stage(db, "shadow", "kenji")

    class Broken:
        def complete(self, *a, **k):
            raise RuntimeError("the new version crashed")

    page.app.state.model = Broken()
    text = get(page)
    assert "<h2>Evidence</h2>" in text and 'id="assist"' not in text
    assert state.recent_runs(db, 10) == []


def test_in_the_opt_in_stage_the_group_is_shown_the_draft_and_the_run_is_stored_as_shown(page, db):
    state.set_stage(db, "opt_in", "kenji")
    state.add_cohort(db, "tomas", "kenji")
    text = get(page, "tomas")
    assert "<h2>Evidence</h2>" in text and 'id="assist"' in text
    runs = state.recent_runs(db, 10)
    assert [(r["mode"], r["actor"], r["decision"]) for r in runs] == [("served", "tomas", "draft")]


def test_in_the_opt_in_stage_everyone_else_keeps_the_current_page_and_nothing_is_run_for_them(page, db):
    state.set_stage(db, "opt_in", "kenji")
    state.add_cohort(db, "tomas", "kenji")
    text = get(page, "anjali")
    assert "<h2>Evidence</h2>" in text and 'id="assist"' not in text
    assert state.recent_runs(db, 10) == []


def test_in_general_everyone_is_shown_the_draft(page, db):
    state.set_stage(db, "general", "kenji")
    assert 'id="assist"' in get(page, "anjali")


def test_after_a_rollback_the_evidence_panel_stays_and_the_assist_is_gone_for_everyone(page, db):
    state.set_stage(db, "general", "kenji")
    state.set_stage(db, "replay", "kenji")
    switches.set_row(db, "GENERATION_ENABLED", "off", "kenji")
    for user in ("tomas", "anjali"):
        text = get(page, user)
        assert "<h2>Evidence</h2>" in text and 'id="assist"' not in text


def test_when_the_release_tables_are_missing_the_new_version_stays_off(page, db):
    state.migrate_down(db)
    text = get(page)
    assert "<h2>Evidence</h2>" in text and 'id="assist"' not in text
