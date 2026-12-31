"""Revenue by region, for orders that have shipped at least once."""
import csv
import sqlite3
from pathlib import Path

from client import fetch_orders

SHIPMENTS_CSV = Path(__file__).parent / "data" / "shipments.csv"

QUERY = """
SELECT o.region AS region,
       COUNT(*)  AS orders,
       ROUND(SUM(o.amount), 2) AS revenue
FROM orders o
JOIN (SELECT DISTINCT order_id FROM shipments) s ON s.order_id = o.id
GROUP BY o.region
ORDER BY o.region
"""


def load_shipments(path: Path = SHIPMENTS_CSV) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def revenue_by_region(orders: list[dict], shipments: list[dict]) -> list[dict]:
    """Join orders to shipments in SQLite and return one row per region."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE orders (id TEXT PRIMARY KEY, region TEXT, amount REAL, placed_at TEXT)")
    con.execute("CREATE TABLE shipments (shipment_id TEXT PRIMARY KEY, order_id TEXT, carrier TEXT, shipped_at TEXT)")
    con.executemany("INSERT INTO orders VALUES (:id, :region, :amount, :placed_at)", orders)
    con.executemany("INSERT INTO shipments VALUES (:shipment_id, :order_id, :carrier, :shipped_at)", shipments)
    con.row_factory = sqlite3.Row
    return [dict(row) for row in con.execute(QUERY)]


def build_report() -> list[dict]:
    return revenue_by_region(fetch_orders(), load_shipments())


if __name__ == "__main__":
    print(f"{'region':<8} {'orders':>6} {'revenue':>10}")
    for row in build_report():
        print(f"{row['region']:<8} {row['orders']:>6} {row['revenue']:>10.2f}")
