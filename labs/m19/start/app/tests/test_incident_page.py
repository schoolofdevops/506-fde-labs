"""The page with the stale-copy rule (module 17). These tests open the ticket page, which reads the access list and the saved copies
from the lab database, so the database must be up (make m17-migrate) and the tickets synced."""
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.connector import store as ticket_store
from app.incident import age
from app.main import create_app
from app.observe import report
from app.settings import Settings


@pytest.fixture
def aged(settings):
    """Every saved copy set back three hours for the test, and put right afterwards."""
    conn = ticket_store.connect(settings.db_dsn)
    try:
        assert age.set_back(conn, 3) > 0
        yield
    finally:
        age.set_back(conn, 0)
        conn.close()


def test_a_copy_older_than_the_limit_gets_a_notice_and_no_draft(settings, tmp_path, aged, monkeypatch):
    # the page's use of the rule is tested here with a reference rule, so this test does not depend on what the learner has written
    monkeypatch.setattr("app.main.incident_rules.may_draft", lambda minutes, limit: minutes is not None and minutes <= limit)
    path = tmp_path / "traces.jsonl"
    cfg = replace(settings, trace_file=path, generation_enabled=True, stale_copy_limit_minutes=60)
    with TestClient(create_app(cfg)) as c:
        html = c.get("/tickets/TKT-48213", headers={"X-Correlation-ID": "inc-1"}).text
    assert 'class="stale-copy"' in html and 'id="draft"' not in html
    mine = [s for s in report.load(path) if s["correlation_id"] == "inc-1" and s["name"] == "assist"]
    assert len(mine) == 1 and mine[0]["attrs"]["fde.draft.blocked"] is True and mine[0]["attrs"]["fde.copy_age_minutes"] >= 180


def test_without_a_limit_the_page_behaves_as_before(settings):
    with TestClient(create_app(replace(settings, generation_enabled=True))) as c:
        assert 'class="stale-copy"' not in c.get("/tickets/TKT-48213").text


def test_from_the_environment_the_limit_is_60_and_it_can_be_turned_off():
    base = {"TICKETING_BASE_URL": "http://x:1", "TICKETING_API_TOKEN": "t"}
    assert Settings.from_env(env_file=None, environ=base).stale_copy_limit_minutes == 60
    assert Settings.from_env(env_file=None, environ={**base, "STALE_COPY_LIMIT_MINUTES": "off"}).stale_copy_limit_minutes is None
    assert Settings.from_env(env_file=None, environ=base).health_checks_data is False


def test_health_stays_ok_by_default_and_asks_about_the_data_when_told_to(settings):
    with TestClient(create_app(settings)) as c:
        assert c.get("/health").json() == {"status": "ok", "service": "app"}
    with TestClient(create_app(replace(settings, health_checks_data=True))) as c:
        body = c.get("/health").json()
    assert set(body) == {"status", "service", "oldest_copy_minutes", "limit_minutes"} and body["limit_minutes"] == 60
