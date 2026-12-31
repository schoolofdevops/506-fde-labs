"""Reconcile the order export with the carrier's scan events and list the orders that need attention."""
import csv
import json
import sys
from datetime import datetime, timezone

from fieldkit.paths import lab_root

import carrier_client

EXPORT = lab_root() / "packs" / "shipments" / "fixtures" / "orders_export.csv"
STALE_HOURS = 48


def load_orders(path=EXPORT) -> list[dict]:
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row["parcels_expected"] = int(row["parcels_expected"])
    return rows


def to_utc(ts: str) -> datetime:
    """Turn a timestamp from any hub into one moment in UTC."""
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)


def dedupe(events: list[dict]) -> tuple[list[dict], int]:
    """Drop events the carrier sent more than once. Returns (unique events, how many were dropped)."""
    seen, unique = set(), []
    for event in events:
        if event["event_id"] in seen:
            continue
        seen.add(event["event_id"])
        unique.append(event)
    return unique, len(events) - len(unique)


def hours_between(later: datetime, earlier: datetime) -> float:
    return round((later - earlier).total_seconds() / 3600, 1)


def classify(order: dict, events: list[dict], as_of: datetime) -> dict | None:
    """Return a queue item for an order that needs attention, or None when it is fully delivered."""
    delivered = [e for e in events if e["status"] == "delivered"]
    if len(delivered) >= order["parcels_expected"]:
        return None
    last_scan = max((to_utc(e["ts"]) for e in events), default=None)
    promised = to_utc(order["promised_by"])
    if delivered:
        reason = "split_incomplete"
    elif last_scan is None or hours_between(as_of, last_scan) > STALE_HOURS:
        reason = "missing_scan"
    elif as_of > promised:
        reason = "late"
    else:
        return None
    return {
        "order_id": order["order_id"],
        "customer": order["customer"],
        "reason": reason,
        "status": "open",
        "parcels_delivered": len(delivered),
        "parcels_expected": order["parcels_expected"],
        "hours_overdue": hours_between(as_of, promised),
        "last_scan_utc": last_scan.strftime("%Y-%m-%dT%H:%M:%SZ") if last_scan else None,
    }


def reconcile(orders: list[dict], events: list[dict], as_of: str) -> dict:
    """The reconciliation report: what arrived, what was dropped, and the queue."""
    unique, skipped = dedupe(events)
    moment = to_utc(as_of)
    by_order: dict[str, list[dict]] = {}
    for event in unique:
        by_order.setdefault(event["order_id"], []).append(event)
    queue = [item for o in orders if (item := classify(o, by_order.get(o["order_id"], []), moment))]
    by_reason: dict[str, int] = {}
    for item in queue:
        by_reason[item["reason"]] = by_reason.get(item["reason"], 0) + 1
    return {
        "as_of": as_of,
        "orders": len(orders),
        "source_count": len(events),
        "synced": len(unique),
        "skipped_duplicate": skipped,
        "quarantined": 0,
        "delivered": len(orders) - len(queue),
        "in_queue": len(queue),
        "by_reason": dict(sorted(by_reason.items())),
        "queue": queue,
    }


def run() -> dict:
    return reconcile(load_orders(), carrier_client.fetch_events(), carrier_client.fetch_as_of())


if __name__ == "__main__":
    report = run()
    if "--json" in sys.argv:
        print(json.dumps(report))
    else:
        print(f"as of               {report['as_of']}")
        print(f"orders in export    {report['orders']}")
        print(f"events received     {report['source_count']}")
        print(f"events used         {report['synced']}")
        print(f"duplicates skipped  {report['skipped_duplicate']}")
        print(f"orders delivered    {report['delivered']}")
        print(f"orders in queue     {report['in_queue']}")
        for reason, count in report["by_reason"].items():
            print(f"  {reason:<18}{count}")
