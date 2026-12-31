"""Seeded data for customer pack one. The same orders and scan events on every machine.

All of it is synthetic. AS_OF is the moment the pack is frozen at: every "hours ago" in the lab is
measured from it, so the numbers in the lab never drift with the wall clock.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

AS_OF = "2026-11-20T12:00:00Z"
_AS_OF = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)

# Each hub writes time its own way. That is the time zone problem of this pack.
HUBS = {"BLR": timedelta(hours=5, minutes=30), "SIN": timedelta(hours=8), "LHR": timedelta(0)}

TWO_PARCELS = {5, 10, 15, 20, 25, 30}
THREE_PARCELS = {12}
SPLIT_INCOMPLETE = {5, 15, 20}      # one parcel delivered, the other still moving
HIDDEN_BY_DUPLICATE = {10, 25}      # same, but the "delivered" event was sent twice
LATE = {3, 8, 17, 22}               # nothing delivered, scanned within the last 48 hours
STALE = {7, 13}                     # nothing delivered, last scan clearly older than 48 hours
NO_EVENTS = {28}                    # the carrier has never scanned it
ZONE_BOUNDARY = {9, 19}             # last scan 48.5 hours ago, written in Singapore time
EXTRA_DUPLICATES = {1, 2, 4, 6, 11, 14, 16}  # a harmless repeat on a delivered order

WAREHOUSES = ("Bengaluru", "Pune")
CUSTOMERS = ("Asha Traders", "Birch Retail", "Cobalt Stores", "Dune Supplies", "Elm Market")


def order_id(i: int) -> str:
    return f"ORD-{10000 + i}"


def parcels(i: int) -> int:
    return 3 if i in THREE_PARCELS else 2 if i in TWO_PARCELS else 1


def promised_by(i: int) -> str:
    return f"2026-11-{14 + i % 5:02d}T18:00:00+05:30"


def orders() -> list[dict]:
    return [
        {
            "order_id": order_id(i),
            "customer": CUSTOMERS[i % len(CUSTOMERS)],
            "warehouse": WAREHOUSES[i % 2],
            "parcels_expected": parcels(i),
            "promised_by": promised_by(i),
        }
        for i in range(1, 31)
    ]


def _stamp(hours_ago: float, hub: str) -> str:
    """The moment `hours_ago` before AS_OF, written the way that hub writes time."""
    moment = _AS_OF - timedelta(hours=hours_ago)
    offset = HUBS[hub]
    local = (moment + offset).strftime("%Y-%m-%dT%H:%M:%S")
    if offset == timedelta(0):
        return local + "Z"
    minutes = int(offset.total_seconds() // 60)
    return f"{local}+{minutes // 60:02d}:{minutes % 60:02d}"


def events() -> list[dict]:
    out: list[dict] = []
    n = 0

    def add(i: int, parcel: int, status: str, hours_ago: float, hub: str) -> dict:
        nonlocal n
        n += 1
        ev = {
            "event_id": f"EVT-{n:05d}",
            "shipment_id": f"SHP-{10000 + i}{parcel}",
            "order_id": order_id(i),
            "status": status,
            "hub": hub,
            "ts": _stamp(hours_ago, hub),
        }
        out.append(ev)
        return ev

    for i in range(1, 31):
        if i in NO_EVENTS:
            continue
        hub = ("BLR", "SIN", "LHR")[i % 3]
        for p in range(1, parcels(i) + 1):
            if i in ZONE_BOUNDARY:
                add(i, p, "picked_up", 80, "BLR")
                add(i, p, "in_transit", 48.5, "SIN")
                continue
            if i in STALE:
                add(i, p, "picked_up", 110, hub)
                add(i, p, "in_transit", 75 + i, hub)
                continue
            if i in LATE:
                add(i, p, "picked_up", 70, hub)
                add(i, p, "in_transit", 6 + i, hub)
                continue
            add(i, p, "picked_up", 150 - i, hub)
            add(i, p, "in_transit", 120 - i, hub)
            unfinished = (i in SPLIT_INCOMPLETE or i in HIDDEN_BY_DUPLICATE) and p == 2
            if unfinished:
                continue
            done = add(i, p, "delivered", 100 - i, hub)
            if (i in HIDDEN_BY_DUPLICATE or i in EXTRA_DUPLICATES) and p == 1:
                out.append(dict(done))  # the carrier sent the same event again
    return out
