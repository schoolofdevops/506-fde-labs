"""Module 7: the mock ticketing API (port 8610) and the partial specification the customer hands over. Offline, synthetic."""
import json
import re
from pathlib import Path

import httpx
import pytest

from mocks.ticketing.testing import running_mock

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "lab-sandbox-token-not-real"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
TRACED = {"TKT-48213": "CUS-1042", "TKT-48377": "CUS-2210", "TKT-48590": "CUS-0877"}


@pytest.fixture
def mock(tmp_path):
    log = tmp_path / "ticketing.log"
    with running_mock(log_file=log) as url:
        yield httpx.Client(base_url=url, headers=AUTH), log


def all_ids(client):
    ids, cursor = [], None
    while True:
        r = client.get("/tickets", params={"limit": 50, **({"cursor": cursor} if cursor else {})}).json()
        ids += [t["id"] for t in r["items"]]
        cursor = r["next_cursor"]
        if not cursor:
            return ids


def test_health_needs_no_token(mock):
    client, _ = mock
    r = httpx.get(str(client.base_url.join("/health")))
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_missing_or_wrong_token_is_401(mock):
    client, _ = mock
    for headers in ({}, {"Authorization": "Bearer nope"}):
        r = httpx.get(str(client.base_url.join("/tickets")), headers=headers)
        assert r.status_code == 401 and r.json() == {"error": "unauthorized"}


def test_sixty_tickets_with_the_three_traced_ones(mock):
    client, _ = mock
    ids = all_ids(client)
    assert len(ids) == 60 and len(set(ids)) == 60
    assert all(re.fullmatch(r"TKT-\d{5}", i) for i in ids)
    for tid, cust in TRACED.items():
        assert client.get(f"/tickets/{tid}").json()["customer"] == cust


def test_the_seed_is_the_same_every_time(tmp_path):
    out = []
    for n in range(2):
        with running_mock(log_file=tmp_path / f"{n}.log") as url:
            out.append(httpx.get(url + "/tickets/TKT-44010", headers=AUTH).json())
    assert out[0] == out[1]


def test_list_defaults_to_twenty_and_pages_by_cursor(mock):
    client, _ = mock
    first = client.get("/tickets").json()
    assert len(first["items"]) == 20 and first["next_cursor"]
    second = client.get("/tickets", params={"cursor": first["next_cursor"]}).json()
    assert not {t["id"] for t in first["items"]} & {t["id"] for t in second["items"]}
    last = client.get("/tickets", params={"cursor": second["next_cursor"]}).json()
    assert len(last["items"]) == 20 and last["next_cursor"] is None


def test_page_size_is_capped_at_fifty_even_when_more_is_asked(mock):
    client, _ = mock
    r = client.get("/tickets", params={"limit": 500}).json()
    assert len(r["items"]) == 50 and r["next_cursor"]


def test_bad_cursor_is_400(mock):
    client, _ = mock
    r = client.get("/tickets", params={"cursor": "zzz"})
    assert r.status_code == 400 and r.json()["error"] == "bad_cursor"


def test_one_ticket_has_its_events_and_the_real_field_names(mock):
    client, _ = mock
    t = client.get("/tickets/TKT-48377").json()
    assert t["id"] == "TKT-48377" and t["status"] == "closed" and t["category"] == "login_access"
    assert "modified_at" in t and "updated_at" not in t
    kinds = [e["kind"] for e in t["events"]]
    assert "reopen" in kinds
    assert [e["ts"] for e in t["events"]] == sorted(e["ts"] for e in t["events"])
    assert set(t["events"][0]) == {"event_id", "ts", "kind", "from_value", "to_value"}


def test_list_items_carry_no_events(mock):
    client, _ = mock
    assert "events" not in client.get("/tickets").json()["items"][0]


def test_every_status_is_one_of_the_contract_values(mock):
    client, _ = mock
    seen = {client.get(f"/tickets/{i}").json()["status"] for i in all_ids(client)}
    assert seen <= {"new", "open", "pending_customer", "resolved", "closed"}


def test_unknown_ticket_is_404_not_found(mock):
    client, _ = mock
    r = client.get("/tickets/TKT-99999")
    assert r.status_code == 404 and r.json() == {"error": "not_found"}


def test_rate_limit_fault_answers_429_once_with_retry_after(mock):
    client, _ = mock
    assert client.post("/_lab/fault", json={"fault": "rate_limit"}).status_code == 200
    r = client.get("/tickets/TKT-48213")
    assert r.status_code == 429 and r.headers["Retry-After"] == "1" and r.json() == {"error": "rate_limited"}
    assert client.get("/tickets/TKT-48213").status_code == 200


def test_reset_clears_the_fault_and_unknown_faults_are_refused(mock):
    client, _ = mock
    client.post("/_lab/fault", json={"fault": "rate_limit"})
    assert client.post("/_lab/reset").status_code == 200
    assert client.get("/tickets/TKT-48213").status_code == 200
    assert client.post("/_lab/fault", json={"fault": "melt"}).status_code == 400


def test_correlation_id_is_echoed_generated_and_logged(mock):
    client, log = mock
    r = client.get("/tickets/TKT-48213", headers={"X-Correlation-ID": "lab-trace-1"})
    assert r.headers["X-Correlation-ID"] == "lab-trace-1"
    other = client.get("/tickets/TKT-48213")
    assert re.fullmatch(r"[0-9a-f]{12}", other.headers["X-Correlation-ID"])
    bad = client.get("/tickets/TKT-48213", headers={"X-Correlation-ID": "x y"})
    assert re.fullmatch(r"[0-9a-f]{12}", bad.headers["X-Correlation-ID"])
    lines = [json.loads(l) for l in log.read_text().splitlines()]
    mine = [l for l in lines if l["correlation_id"] == "lab-trace-1"]
    assert len(mine) == 1
    assert mine[0]["service"] == "ticketing" and mine[0]["event"] == "request" and mine[0]["path"] == "/tickets/TKT-48213"
    assert mine[0]["status"] == 200 and mine[0]["ts"].endswith("Z") and isinstance(mine[0]["duration_ms"], (int, float))


# The partial specification the customer hands over. It is wrong in exactly three places.

SPEC = ROOT / "packs" / "support" / "fixtures" / "ticketing-api-partial.md"


def test_the_spec_exists_and_is_labelled_partial_and_synthetic():
    text = SPEC.read_text(encoding="utf-8")
    assert "partial" in text.lower() and "synthetic" in text.lower()
    assert "/Users/" not in text


def test_the_spec_is_wrong_in_exactly_the_three_documented_ways(mock):
    client, _ = mock
    spec = SPEC.read_text(encoding="utf-8")
    # gap 1: the spec says pages can hold 500; the API stops at 50
    assert re.search(r"maximum\s*(?:is\s*)?\**500", spec, re.I) and len(client.get("/tickets", params={"limit": 500}).json()["items"]) == 50
    # gap 2: the spec names a field updated_at; the API sends modified_at
    assert "updated_at" in spec and "modified_at" not in spec and "updated_at" not in client.get("/tickets/TKT-48213").json()
    # gap 3: the spec never mentions throttling; the API answers 429 with Retry-After
    assert "429" not in spec and "Retry-After" not in spec
    # everything else it says is true
    assert "unauthorized" in spec and "not_found" in spec
    for status in ("new", "open", "pending_customer", "resolved", "closed"):
        assert status in spec
