"""The two measures the ERP data can show today, and the fields of a record that do not reach the canonical record. Pure functions."""
from __future__ import annotations


def stockout_item_days(snapshots: list[dict]) -> int:
    """One part with a warehouse count of zero on one day is one stockout item-day."""
    return sum(1 for s in snapshots if s["on_hand"] == 0)


def expedited_orders(orders: list[dict]) -> int:
    """Distinct purchase orders marked expedited."""
    return len({o["po_id"] for o in orders if o.get("expedited")})


def late_open_orders(orders: list[dict], as_of_date: str) -> list[dict]:
    """The last copy of each order, if it is still open or partly received after its promised date."""
    latest: dict[str, dict] = {}
    for o in orders:
        latest[o["po_id"]] = o
    return [o for o in latest.values() if o["status"] in ("open", "partially_received") and o["promised_date"] < as_of_date]


def baselines(snapshots: list[dict], orders: list[dict]) -> list[tuple[str, int, str]]:
    return [("stockout item-days", stockout_item_days(snapshots), "warehouse counts of zero, one count per part per day, over the days the ERP holds"),
            ("expedited purchase orders", expedited_orders(orders), "distinct purchase orders marked expedited")]


def field_carry(records: list[dict], used: dict[str, str]) -> list[tuple[str, str, int]]:
    """For each field of a source record: the canonical field it becomes (or `-`), and how many different values the source holds for it.

    `used` maps a canonical field name to the source field the profile reads it from."""
    carried = {source: canonical for canonical, source in used.items() if source}
    return [(f, carried.get(f, "-"), len({str(r.get(f)) for r in records})) for f in records[0]]
