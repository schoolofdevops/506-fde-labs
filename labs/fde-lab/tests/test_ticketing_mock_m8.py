"""Module 8: what the sandbox ticketing API adds for the connector: modified_since, duplicate_events, schema_change."""
import httpx
import pytest

from mocks.ticketing.testing import running_mock

TOKEN = "lab-sandbox-token-not-real"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def api(tmp_path):
    with running_mock(log_file=tmp_path / "ticketing.log") as url:
        yield httpx.Client(base_url=url, headers=AUTH)


def walk(api, limit=25, **params):
    items, cursor = [], None
    while True:
        r = api.get("/tickets", params={"limit": limit, **params, **({"cursor": cursor} if cursor else {})}).json()
        items += r["items"]
        cursor = r["next_cursor"]
        if not cursor:
            return items


def test_modified_since_is_inclusive_and_keeps_paging(api):
    everything = walk(api)
    stamps = sorted(t["modified_at"] for t in everything)
    cut = stamps[40]
    newer = walk(api, limit=7, modified_since=cut)
    assert {t["id"] for t in newer} == {t["id"] for t in everything if t["modified_at"] >= cut}
    assert any(t["modified_at"] == cut for t in newer)  # inclusive: the boundary record comes back


def test_modified_since_that_is_not_a_time_is_a_400(api):
    assert api.get("/tickets", params={"modified_since": "yesterday"}).status_code == 400


def test_duplicate_events_repeats_the_last_record_of_each_full_page_and_adds_one_conflicting_copy(api):
    clean = walk(api)
    assert len(clean) == 60
    assert api.post("/_lab/fault", json={"fault": "duplicate_events"}).status_code == 200
    noisy = walk(api, limit=25)
    assert len(noisy) == 63
    ids = [t["id"] for t in noisy]
    repeated = {i for i in ids if ids.count(i) > 1}
    assert len(repeated) == 3
    copies = {}
    for t in noisy:
        copies.setdefault(t["id"], []).append(t)
    different = [i for i in repeated if len({(t["status"], t["modified_at"]) for t in copies[i]}) > 1 or len({t["subject"] for t in copies[i]}) > 1]
    assert len(different) == 1
    a, b = copies[different[0]]
    assert a["modified_at"] == b["modified_at"] and a["status"] != b["status"]


def test_duplicate_events_stays_on_until_it_is_turned_off(api):
    api.post("/_lab/fault", json={"fault": "duplicate_events"})
    assert len(walk(api)) == 63 and len(walk(api)) == 63
    api.post("/_lab/fault", json={"fault": "off"})
    assert len(walk(api)) == 60


def test_schema_change_renames_modified_at_in_the_list_and_off_restores_it(api):
    api.post("/_lab/fault", json={"fault": "schema_change"})
    item = api.get("/tickets", params={"limit": 1}).json()["items"][0]
    assert "modified_at" not in item and "updated_at" in item
    api.post("/_lab/fault", json={"fault": "off"})
    assert "modified_at" in api.get("/tickets", params={"limit": 1}).json()["items"][0]


def test_faults_can_be_combined_with_rate_limit(api):
    api.post("/_lab/fault", json={"fault": "duplicate_events"})
    api.post("/_lab/fault", json={"fault": "rate_limit"})
    assert api.get("/tickets").status_code == 429
    assert api.get("/tickets").status_code == 200
    assert len(walk(api)) == 63  # the duplicate fault is still on


def test_reset_clears_every_fault(api):
    for f in ("duplicate_events", "schema_change", "rate_limit"):
        api.post("/_lab/fault", json={"fault": f})
    api.post("/_lab/reset")
    assert len(walk(api)) == 60 and "modified_at" in walk(api)[0]
