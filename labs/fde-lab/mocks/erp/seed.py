"""Seeded data for customer pack three: the ERP of Marlow Pumps, a pump manufacturer. The same records on every machine.

All of it is synthetic. The ERP counts stock in `each`. The supplier sheet (packs/purchasing/fixtures/suppliers.csv) sells most parts by the case.
AS_OF is the moment the pack is frozen at, so the numbers in the lab never drift with the wall clock.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

AS_OF = "2026-12-14T06:00:00Z"
FIRST_DAY = date(2026, 11, 16)
DAYS = 28

NAMES = ("Mechanical seal 25 mm", "Mechanical seal 40 mm", "Impeller 120 mm", "Impeller 160 mm", "Shaft sleeve", "Bearing 6205",
         "Bearing 6308", "O-ring kit", "Casing gasket", "Coupling insert", "Wear ring", "Fastener set M12")

# item id -> (supplier, supplier sku, pack unit, pieces in a pack, price per pack in INR, lead time in days, minimum packs)
SUPPLIERS = {
    "ITM-0101": ("Karan Seals", "KS-25M", "case", 12, 5400, 14, 2),
    "ITM-0102": ("Karan Seals", "KS-40M", "case", 12, 7200, 14, 2),
    "ITM-0103": ("Bluefin Castings", "BF-IMP120", "each", 1, 3100, 21, 4),
    "ITM-0104": ("Bluefin Castings", "BF-IMP160", "each", 1, 4800, 21, 4),
    "ITM-0105": ("Orbit Bearings", "OB-SLV", "case", 10, 2600, 10, 3),
    "ITM-0106": ("Orbit Bearings", "OB-6205", "case", 20, 3900, 12, 2),
    "ITM-0107": ("Orbit Bearings", "OB-6308", "case", 20, 8100, 12, 2),
    "ITM-0108": ("Karan Seals", "KS-ORK", "case", 24, 1800, 14, 1),
    "ITM-0109": ("Tessel Industrial", "TI-CSG", "case", 50, 2200, 9, 2),
    "ITM-0110": ("Tessel Industrial", "TI-CPI", "case", 25, 3500, 9, 2),
    "ITM-0111": ("Bluefin Castings", "BF-WR", "each", 1, 900, 21, 10),
    "ITM-0112": ("Tessel Industrial", "TI-M12", "case", 100, 1500, 7, 1),
}
SHEET_COLUMNS = ("supplier", "supplier_sku", "item_id", "pack_unit", "pack_qty", "price_per_pack_inr", "lead_time_days", "min_order_packs")

# item id -> the days (0 is FIRST_DAY) on which the warehouse count was zero
STOCKOUT_DAYS = {"ITM-0102": (3, 4, 5, 6), "ITM-0103": (10, 11, 12), "ITM-0105": (20, 21, 22, 23, 24), "ITM-0107": (8, 9), "ITM-0111": (15, 16, 17)}

_STATUS_CYCLE = ("received", "received", "open", "partially_received", "open", "received", "cancelled")
_FIRST_UPDATE = datetime(2026, 11, 10, 3, 30, tzinfo=timezone.utc)   # 09:00 in India


def item_id(index: int) -> str:
    return f"ITM-{101 + index:04d}"


def supplier_rows() -> list[dict]:
    return [dict(zip(SHEET_COLUMNS, (v[0], v[1], k, v[2], v[3], v[4], v[5], v[6]))) for k, v in SUPPLIERS.items()]


def _on_hand(index: int, day: int) -> int:
    if day in STOCKOUT_DAYS.get(item_id(index), ()):
        return 0
    return 30 + (index * 11 + day * 7) % 45


def snapshots() -> list[dict]:
    rows = []
    for day in range(DAYS):
        for index in range(12):
            rows.append({"snapshot_id": f"SNP-{len(rows) + 1:05d}", "item_id": item_id(index),
                         "date": (FIRST_DAY + timedelta(days=day)).isoformat(), "on_hand": _on_hand(index, day)})
    return rows


def items() -> list[dict]:
    return [{"item_id": item_id(i), "name": NAMES[i], "uom": "each", "reorder_point": 20 + (i * 9) % 30,
             "on_hand": _on_hand(i, DAYS - 1)} for i in range(12)]


def _stamp(moment_utc: datetime, offset_minutes: int) -> str:
    """The moment written the way one site writes time: its own offset, or Z."""
    if offset_minutes == 0:
        return moment_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    sign = "+" if offset_minutes > 0 else "-"
    local = moment_utc + timedelta(minutes=offset_minutes)
    h, m = divmod(abs(offset_minutes), 60)
    return local.strftime("%Y-%m-%dT%H:%M:%S") + f"{sign}{h:02d}:{m:02d}"


def _offset(i: int) -> int:
    return 0 if i % 5 == 0 else 480 if i % 3 == 0 else 330


def _base_orders() -> list[dict]:
    out = []
    for i in range(1, 31):
        item = item_id((i - 1) % 12)
        supplier, _, pack_unit, _, _, _, _ = SUPPLIERS[item]
        out.append({"po_id": f"PO-{20100 + i}", "item_id": item, "supplier": supplier, "status": _STATUS_CYCLE[i % 7],
                    "qty": 2 + (i * 3) % 9, "unit": pack_unit,
                    "promised_date": (date(2026, 11, 18) + timedelta(days=(i * 3) % 27)).isoformat(), "expedited": i % 7 == 0,
                    "updated_at": _stamp(_FIRST_UPDATE + timedelta(hours=17 * i), _offset(i))})
    return out


def purchase_orders() -> list[dict]:
    """35 records: 30 orders, two of them sent again with a later promised date, and three exact repeats of earlier records."""
    base = _base_orders()
    resent = []
    for i in (8, 15):
        o = dict(base[i - 1])
        o["status"] = "open"
        o["promised_date"] = (date.fromisoformat(o["promised_date"]) + timedelta(days=6)).isoformat()
        o["updated_at"] = _stamp(_FIRST_UPDATE + timedelta(hours=17 * i + 24), _offset(i))
        resent.append(o)
    repeats = [dict(base[i - 1]) for i in (5, 12, 20)]
    return base + resent + repeats


def late_open_orders() -> list[dict]:
    """Distinct orders (latest copy of each) still open or partly received after their promised date."""
    latest: dict[str, dict] = {}
    for p in purchase_orders():
        latest[p["po_id"]] = p
    return [p for p in latest.values() if p["status"] in ("open", "partially_received") and p["promised_date"] < AS_OF[:10]]


def stockout_item_days() -> int:
    return sum(1 for r in snapshots() if r["on_hand"] == 0)


def expedited_orders() -> int:
    return len({p["po_id"] for p in purchase_orders() if p["expedited"]})
