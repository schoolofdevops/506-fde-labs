"""The page with spans (module 16): one request is one trace under one correlation ID, a health check leaves no span, and the page
counts its requests. These tests open the ticket page, which reads the access list from the lab database, so the database must be up
(make m16-migrate)."""
from dataclasses import replace

from fastapi.testclient import TestClient

from app.main import create_app
from app.observe import report, tracing

TRACE, PARENT = "4bf92f3577b34da6a3ce929d0e0e4736", "00f067aa0ba902b7"
CANARY = "m16-canary-value"


def test_a_page_request_is_one_trace_with_one_correlation_id_and_no_header_value(settings, tmp_path):
    path = tmp_path / "traces.jsonl"
    with TestClient(create_app(replace(settings, trace_file=path))) as c:
        r = c.get("/tickets/TKT-48213", headers={"X-Correlation-ID": "t-1", "traceparent": f"00-{TRACE}-{PARENT}-01",
                                                  "Authorization": f"Bearer {CANARY}", "X-Canary": CANARY})
    assert r.status_code == 200
    mine = [s for s in report.load(path) if s["correlation_id"] == "t-1"]
    assert {"api", "connector", "database"} <= {s["boundary"] for s in mine}
    assert {s["trace_id"] for s in mine} == {TRACE}
    server = [s for s in mine if s["boundary"] == "api" and "http.response.status_code" in s["attrs"]]
    assert len(server) == 1 and server[0]["parent_id"] == PARENT and server[0]["name"] == "GET /tickets/{ticket_id}"
    assert CANARY not in path.read_text()


def test_a_health_check_is_not_a_request_and_leaves_no_span(settings, tmp_path):
    path = tmp_path / "traces.jsonl"
    with TestClient(create_app(replace(settings, trace_file=path))) as c:
        c.get("/health")
    assert report.load(path) == []


def test_without_a_trace_file_the_page_writes_no_span_and_still_works(client):
    assert client.get("/tickets/TKT-48213").status_code == 200
    assert not tracing.enabled()


def test_the_page_counts_a_request_and_a_health_check_is_not_one(client):
    client.get("/health")
    client.get("/tickets/TKT-48213")
    rows = client.get("/_lab/metrics").json()["metrics"]
    total = sum(r["value"] for r in rows if r["name"] == "app.requests")
    assert total == 1
