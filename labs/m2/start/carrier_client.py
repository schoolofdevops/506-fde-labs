"""Supplied client for the carrier API. It follows the cursor and waits on a 429. You do not need to edit it."""
import os
import time

import httpx

BASE_URL = os.environ.get("CARRIER_API", "http://127.0.0.1:8611")
MAX_RETRIES = 3


def _get(http: httpx.Client, url: str, params: dict | None = None) -> dict:
    for attempt in range(MAX_RETRIES + 1):
        response = http.get(url, params=params)
        if response.status_code == 429 and attempt < MAX_RETRIES:
            time.sleep(float(response.headers.get("Retry-After", "1")))
            continue
        response.raise_for_status()
        return response.json()
    raise RuntimeError("unreachable")


def fetch_events(base_url: str | None = None) -> list[dict]:
    """Every scan event the carrier holds, in the order the carrier sent them."""
    base_url = base_url or os.environ.get("CARRIER_API", BASE_URL)
    events, cursor = [], None
    with httpx.Client(timeout=5) as http:
        while True:
            page = _get(http, f"{base_url}/events", {"cursor": cursor})
            events.extend(page["items"])
            cursor = page["next_cursor"]
            if cursor is None:
                return events


def fetch_as_of(base_url: str | None = None) -> str:
    """The moment this practice data is frozen at. Every "hours ago" is measured from it."""
    base_url = base_url or os.environ.get("CARRIER_API", BASE_URL)
    with httpx.Client(timeout=5) as http:
        return _get(http, f"{base_url}/health")["as_of"]
