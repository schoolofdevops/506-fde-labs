from datetime import datetime, timezone

import reconcile

AS_OF = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


def order(parcels=1):
    return {"order_id": "ORD-1", "customer": "Test", "warehouse": "Pune", "parcels_expected": parcels, "promised_by": "2026-11-15T18:00:00+05:30"}


def event(n, status, ts, shipment="SHP-1"):
    return {"event_id": f"EVT-{n}", "shipment_id": shipment, "order_id": "ORD-1", "status": status, "hub": "SIN", "ts": ts}


def test_the_same_moment_written_by_three_hubs_is_one_moment():
    assert reconcile.to_utc("2026-11-18T11:30:00Z") == reconcile.to_utc("2026-11-18T17:00:00+05:30")
    assert reconcile.to_utc("2026-11-18T11:30:00Z") == reconcile.to_utc("2026-11-18T19:30:00+08:00")


def test_a_repeated_event_is_dropped_and_counted():
    first = event(1, "delivered", "2026-11-18T11:30:00Z")
    unique, skipped = reconcile.dedupe([first, dict(first), event(2, "in_transit", "2026-11-17T11:30:00Z")])
    assert [e["event_id"] for e in unique] == ["EVT-1", "EVT-2"]
    assert skipped == 1


def test_a_fully_delivered_order_is_not_in_the_queue():
    assert reconcile.classify(order(), [event(1, "delivered", "2026-11-15T10:00:00Z")], AS_OF) is None


def test_one_parcel_of_two_delivered_is_split_incomplete():
    events = [event(1, "delivered", "2026-11-15T10:00:00Z"), event(2, "in_transit", "2026-11-15T10:00:00Z", "SHP-2")]
    assert reconcile.classify(order(parcels=2), events, AS_OF)["reason"] == "split_incomplete"


def test_a_scan_48_and_a_half_hours_ago_in_singapore_time_is_a_missing_scan():
    item = reconcile.classify(order(), [event(1, "in_transit", "2026-11-18T19:30:00+08:00")], AS_OF)
    assert item["reason"] == "missing_scan"


def test_a_recent_scan_on_an_overdue_order_is_late():
    item = reconcile.classify(order(), [event(1, "in_transit", "2026-11-20T08:00:00Z")], AS_OF)
    assert item["reason"] == "late"
    assert item["hours_overdue"] == 119.5
