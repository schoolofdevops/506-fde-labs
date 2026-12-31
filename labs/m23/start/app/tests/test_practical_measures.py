"""Module 23, test first: the two measures and the fields that do not reach the canonical record. Pure: the seeded ERP data is passed in."""
from app.practical import measures
from mocks.erp import seed


def test_the_stockout_item_days_are_the_warehouse_counts_of_zero():
    assert measures.stockout_item_days(seed.snapshots()) == 17
    assert measures.stockout_item_days([{"on_hand": 3}, {"on_hand": 0}, {"on_hand": 0}]) == 2


def test_expedited_orders_are_counted_once_per_order():
    assert measures.expedited_orders(seed.purchase_orders()) == 4
    assert measures.expedited_orders([{"po_id": "PO-1", "expedited": True}, {"po_id": "PO-1", "expedited": True}]) == 1


def test_late_open_orders_use_the_latest_copy_of_each_order():
    pos = [{"po_id": "PO-1", "status": "open", "promised_date": "2026-12-01", "updated_at": "a"},
           {"po_id": "PO-1", "status": "received", "promised_date": "2026-12-01", "updated_at": "b"},
           {"po_id": "PO-2", "status": "open", "promised_date": "2026-12-20", "updated_at": "a"}]
    assert measures.late_open_orders(pos, "2026-12-14") == []
    assert len(measures.late_open_orders(pos[:1] + pos[2:], "2026-12-14")) == 1


def test_baselines_come_back_in_the_order_the_page_prints_them():
    rows = measures.baselines(seed.snapshots(), seed.purchase_orders())
    assert [(name, value) for name, value, _ in rows] == [("stockout item-days", 17), ("expedited purchase orders", 4)]


def test_fields_that_do_not_reach_the_canonical_record():
    used = {"id": "po_id", "title": "item_id", "status": "status", "modified_at": "updated_at", "kind": "supplier"}
    rows = measures.field_carry(seed.purchase_orders(), used)
    assert [r[0] for r in rows if r[1] == "-"] == ["qty", "unit", "promised_date", "expedited"]
    assert dict((r[0], r[1]) for r in rows)["po_id"] == "id"
    assert dict((r[0], r[2]) for r in rows)["unit"] == 2
