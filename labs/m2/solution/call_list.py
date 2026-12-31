"""Optional: the orders that need a phone call to the carrier, and what to ask."""
import carrier_client
import queue_web
import reconcile

if __name__ == "__main__":
    events, _ = reconcile.dedupe(carrier_client.fetch_events())
    queue = queue_web.build_queue(reconcile.load_orders(), events, carrier_client.fetch_as_of())
    calls = [i for i in queue if i["reason"] == "missing_scan"]
    print(f"{len(calls)} orders need a call to the carrier")
    for item in calls:
        last = item["last_scan_utc"] or "never scanned"
        print(f"{item['order_id']}  {item['customer']:<14} last scan: {last}")
