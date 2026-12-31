"""Module 23, test first: the seeded ERP of customer pack three (Marlow Pumps). Pure: nothing is started.

The seed is the one source of truth for the practice ERP (mocks/erp). The supplier sheet in the pack (packs/purchasing/fixtures/suppliers.csv)
must say the same thing about suppliers and packs as the seed says about purchase orders.
"""
import csv
import re
from datetime import date
from pathlib import Path

from mocks.erp import seed

ROOT = Path(__file__).resolve().parent.parent
SHEET = ROOT / "packs" / "purchasing" / "fixtures" / "suppliers.csv"


def test_twelve_items_all_counted_in_each():
    items = seed.items()
    assert len(items) == 12 and {i["uom"] for i in items} == {"each"}
    assert all(re.fullmatch(r"ITM-\d{4}", i["item_id"]) for i in items)


def test_snapshots_cover_every_item_for_28_days():
    rows = seed.snapshots()
    assert len(rows) == 12 * 28 and len({r["snapshot_id"] for r in rows}) == len(rows)
    assert min(r["date"] for r in rows) == "2026-11-16" and max(r["date"] for r in rows) == "2026-12-13"
    assert all(isinstance(r["on_hand"], int) and r["on_hand"] >= 0 for r in rows)


def test_the_stockout_item_days_are_17_over_5_items():
    zero = [r for r in seed.snapshots() if r["on_hand"] == 0]
    assert len(zero) == 17 and len({r["item_id"] for r in zero}) == 5


def test_purchase_orders_have_35_records_32_distinct_versions_and_3_exact_repeats():
    pos = seed.purchase_orders()
    assert len(pos) == 35
    assert len({(p["po_id"], p["updated_at"]) for p in pos}) == 32
    assert len({p["po_id"] for p in pos}) == 30
    assert all(re.fullmatch(r"PO-\d{5}", p["po_id"]) for p in pos)
    assert {p["status"] for p in pos} == {"open", "partially_received", "received", "cancelled"}


def test_four_expedited_orders_and_two_orders_re_sent_with_a_later_promise():
    pos = seed.purchase_orders()
    assert len({p["po_id"] for p in pos if p["expedited"]}) == 4
    by_id = {}
    for p in pos:
        by_id.setdefault(p["po_id"], []).append(p)
    moved = [v for v in by_id.values() if len({x["promised_date"] for x in v}) > 1]
    assert len(moved) == 2


def test_some_open_orders_are_past_their_promised_date():
    late = seed.late_open_orders()
    assert late and all(p["status"] in ("open", "partially_received") and p["promised_date"] < seed.AS_OF[:10] for p in late)


def test_orders_are_written_in_cases_for_case_suppliers_and_in_each_otherwise():
    sheet = {r["item_id"]: r for r in seed.supplier_rows()}
    for p in seed.purchase_orders():
        assert p["unit"] == sheet[p["item_id"]]["pack_unit"] and p["supplier"] == sheet[p["item_id"]]["supplier"]


def test_times_carry_their_own_offset_and_there_are_three_forms():
    assert {p["updated_at"][19:] for p in seed.purchase_orders()} == {"+05:30", "+08:00", "Z"}
    assert all(date.fromisoformat(p["promised_date"]) for p in seed.purchase_orders())


def test_the_supplier_sheet_in_the_pack_says_what_the_seed_says():
    with SHEET.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows == [{k: str(v) for k, v in r.items()} for r in seed.supplier_rows()]
