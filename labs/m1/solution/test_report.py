import report

ORDERS = [
    {"id": "ORD-1", "region": "north", "amount": 100.0, "placed_at": "2026-11-01T00:00:00Z"},
    {"id": "ORD-2", "region": "north", "amount": 50.0, "placed_at": "2026-11-02T00:00:00Z"},
    {"id": "ORD-3", "region": "south", "amount": 70.0, "placed_at": "2026-11-03T00:00:00Z"},
]


def shipment(n, order_id):
    return {"shipment_id": f"SHP-{n}", "order_id": order_id, "carrier": "swiftline", "shipped_at": "2026-11-05T00:00:00Z"}


def test_an_order_without_a_shipment_is_not_counted():
    rows = report.revenue_by_region(ORDERS, [shipment(1, "ORD-1")])
    assert [r["region"] for r in rows] == ["north"]
    assert rows[0]["revenue"] == 100.0


def test_each_region_gets_one_row():
    rows = report.revenue_by_region(ORDERS, [shipment(1, "ORD-1"), shipment(2, "ORD-3")])
    assert [r["region"] for r in rows] == ["north", "south"]


def test_a_split_shipment_is_counted_once():
    # ORD-1 left in two parcels. Its 100.0 must be counted once, not twice.
    rows = report.revenue_by_region(ORDERS, [shipment(1, "ORD-1"), shipment(2, "ORD-1")])
    assert rows[0]["orders"] == 1
    assert rows[0]["revenue"] == 100.0
