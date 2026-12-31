"""Client for the orders API. Fetches every order, page by page."""
import os
import time

import httpx

BASE_URL = os.environ.get("ORDERS_API", "http://127.0.0.1:8601")
MAX_RETRIES = 3


def get_page(http: httpx.Client, base_url: str, cursor: str | None) -> dict:
    """Get one page. On 429, wait for Retry-After and try again, at most MAX_RETRIES times."""
    for attempt in range(MAX_RETRIES + 1):
        response = http.get(f"{base_url}/orders", params={"cursor": cursor})
        if response.status_code == 429 and attempt < MAX_RETRIES:
            time.sleep(float(response.headers.get("Retry-After", "1")))
            continue
        response.raise_for_status()
        return response.json()
    raise RuntimeError("unreachable")


def fetch_orders(base_url: str = BASE_URL) -> list[dict]:
    """Return every order the API holds."""
    orders = []
    cursor = None
    with httpx.Client(timeout=5) as http:
        while True:
            data = get_page(http, base_url, cursor)
            orders.extend(data["items"])
            cursor = data["next_cursor"]
            if cursor is None:
                break
    return orders


if __name__ == "__main__":
    found = fetch_orders()
    print(f"fetched {len(found)} orders")
