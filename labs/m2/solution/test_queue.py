from fastapi.testclient import TestClient

import queue_web

ORDERS = [
    {"order_id": "ORD-1", "customer": "Asha Traders", "warehouse": "Pune", "parcels_expected": 1, "promised_by": "2026-11-18T18:00:00+05:30"},
    {"order_id": "ORD-2", "customer": "Birch Retail", "warehouse": "Pune", "parcels_expected": 1, "promised_by": "2026-11-15T18:00:00+05:30"},
    {"order_id": "ORD-3", "customer": "Cobalt Stores", "warehouse": "Pune", "parcels_expected": 1, "promised_by": "2026-11-19T18:00:00+05:30"},
]
EVENTS = [
    {"event_id": "EVT-1", "shipment_id": "SHP-1", "order_id": "ORD-1", "status": "in_transit", "hub": "LHR", "ts": "2026-11-20T08:00:00Z"},
    {"event_id": "EVT-2", "shipment_id": "SHP-2", "order_id": "ORD-2", "status": "in_transit", "hub": "LHR", "ts": "2026-11-20T09:00:00Z"},
    {"event_id": "EVT-4", "shipment_id": "SHP-3", "order_id": "ORD-3", "status": "in_transit", "hub": "SIN", "ts": "2026-11-18T19:30:00+08:00"},
    {"event_id": "EVT-3", "shipment_id": "SHP-3", "order_id": "ORD-3", "status": "picked_up", "hub": "BLR", "ts": "2026-11-17T09:30:00+05:30"},
]
AS_OF = "2026-11-20T12:00:00Z"


def test_the_order_nobody_can_locate_is_first_then_the_longest_overdue():
    queue = queue_web.build_queue(ORDERS, EVENTS, AS_OF)
    assert [i["order_id"] for i in queue] == ["ORD-3", "ORD-2", "ORD-1"]


def test_evidence_lists_every_scan_oldest_first_with_both_times():
    found = queue_web.evidence_for("ORD-3", ORDERS, EVENTS)
    assert [s["event_id"] for s in found["events"]] == ["EVT-3", "EVT-4"]
    assert found["events"][1]["source_ts"] == "2026-11-18T19:30:00+08:00"
    assert found["events"][1]["utc"] == "2026-11-18T11:30:00Z"


def test_the_order_page_shows_the_evidence(monkeypatch):
    monkeypatch.setattr(queue_web, "load", lambda: (ORDERS, EVENTS, AS_OF))
    page = TestClient(queue_web.app).get("/order/ORD-3").text
    assert "2026-11-18T19:30:00+08:00" in page and "2026-11-18T11:30:00Z" in page


def test_an_unknown_order_is_a_404(monkeypatch):
    monkeypatch.setattr(queue_web, "load", lambda: (ORDERS, EVENTS, AS_OF))
    assert TestClient(queue_web.app).get("/order/ORD-999").status_code == 404
