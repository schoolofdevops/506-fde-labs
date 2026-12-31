"""Client for the orders API. Fetches every order, page by page."""
import os

import httpx

BASE_URL = os.environ.get("ORDERS_API", "http://127.0.0.1:8601")


def fetch_orders(base_url: str = BASE_URL) -> list[dict]:
    """Return every order the API holds."""
    orders = []
    cursor = None
    while True:
        response = httpx.get(f"{base_url}/orders", params={"cursor": cursor})
        data = response.json()
        orders.extend(data["items"])
        cursor = data["next_cursor"]
        if cursor is None:
            break
    return orders


if __name__ == "__main__":
    found = fetch_orders()
    print(f"fetched {len(found)} orders")
