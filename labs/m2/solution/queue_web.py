"""The exception queue: which order to look at next, and the evidence behind it."""
from html import escape

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

import carrier_client
import reconcile

app = FastAPI(title="Exception queue")

REASON_ORDER = {"missing_scan": 0, "split_incomplete": 1, "late": 2}


def load() -> tuple[list[dict], list[dict], str]:
    """Orders, unique events and the as-of moment."""
    events, _ = reconcile.dedupe(carrier_client.fetch_events())
    return reconcile.load_orders(), events, carrier_client.fetch_as_of()


def priority(item: dict):
    """Sort key: the order nobody can locate comes first, then the longest overdue."""
    return (REASON_ORDER[item["reason"]], -item["hours_overdue"])


def build_queue(orders: list[dict], events: list[dict], as_of: str) -> list[dict]:
    return sorted(reconcile.reconcile(orders, events, as_of)["queue"], key=priority)


def evidence_for(order_id: str, orders: list[dict], events: list[dict]) -> dict | None:
    """Everything we know about one order: its export row and every scan, oldest first."""
    order = next((o for o in orders if o["order_id"] == order_id), None)
    if order is None:
        return None
    scans = [
        {
            "event_id": e["event_id"],
            "shipment_id": e["shipment_id"],
            "status": e["status"],
            "hub": e["hub"],
            "source_ts": e["ts"],
            "utc": reconcile.to_utc(e["ts"]).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        for e in events
        if e["order_id"] == order_id
    ]
    return {"order": order, "events": sorted(scans, key=lambda s: s["utc"])}


def _table(headers: list[str], rows: list[list]) -> str:
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table border='1' cellpadding='4'><tr>{head}</tr>{body}</table>"


@app.get("/queue.json")
def queue_json():
    return build_queue(*load())


@app.get("/", response_class=HTMLResponse)
def index():
    rows = [
        [
            f"<a href='/order/{escape(i['order_id'])}'>{escape(i['order_id'])}</a>",
            escape(i["customer"]),
            i["reason"],
            f"{i['parcels_delivered']} of {i['parcels_expected']}",
            i["hours_overdue"],
            i["last_scan_utc"] or "never scanned",
        ]
        for i in build_queue(*load())
    ]
    headers = ["order", "customer", "reason", "parcels delivered", "hours overdue", "last scan (UTC)"]
    return f"<h1>Exception queue</h1><p>{len(rows)} orders need attention. Top of the list first.</p>{_table(headers, rows)}"


@app.get("/order/{order_id}", response_class=HTMLResponse)
def order_page(order_id: str):
    orders, events, _ = load()
    found = evidence_for(order_id, orders, events)
    if found is None:
        raise HTTPException(status_code=404, detail="no such order in the export")
    o = found["order"]
    scans = [[s["event_id"], s["shipment_id"], s["status"], s["hub"], s["source_ts"], s["utc"]] for s in found["events"]]
    evidence = _table(["event", "shipment", "status", "hub", "time as the hub wrote it", "time in UTC"], scans) if scans else "<p>No scan evidence yet.</p>"
    return (
        f"<h1>{escape(o['order_id'])}</h1>"
        f"<p>Customer: {escape(o['customer'])}. Warehouse: {escape(o['warehouse'])}. "
        f"Parcels expected: {o['parcels_expected']}. Promised by: {escape(o['promised_by'])}.</p>"
        f"<h2>Evidence from the carrier</h2>{evidence}<p><a href='/'>Back to the queue</a></p>"
    )
