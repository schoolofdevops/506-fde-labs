"""Map three tickets across three systems: tickets, entitlements and document versions.

The ticketing system calls a customer CUS-1042. The entitlements export writes the same customer as cus-1042,
CUS2210 or 877. The documents come in versions, and the one that mattered is the one in force on the day the
ticket was created. All data is synthetic.

Run it from labs/fde-lab/ after a sync:   uv run python m8/map_ids.py
It writes m8/id-map.csv and says which tickets it could not map.
"""
import csv
from pathlib import Path

from app.connector import store
from app.settings import Settings

LAB = Path(__file__).resolve().parent.parent
FIXTURES = LAB / "packs" / "support" / "fixtures"
TRACED = ("TKT-48213", "TKT-48377", "TKT-48590")
DOC_FOR_CATEGORY = {"data_export": "DOC-101", "login_access": "DOC-204", "billing": "DOC-310"}


def normalize_customer(ref: str) -> str:
    """Turn an account reference from the entitlements export into the ticketing form, CUS-NNNN."""
    digits = "".join(c for c in ref if c.isdigit())
    return f"CUS-{int(digits):04d}"


def version_in_force(versions: list[dict], doc_id: str, day: str) -> int:
    """The version of doc_id in force on `day` (YYYY-MM-DD): the highest version effective on or before that day."""
    return max(int(v["version"]) for v in versions if v["doc_id"] == doc_id and v["effective_date"] <= day)


def read_csv(name: str) -> list[dict]:
    with (FIXTURES / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main() -> int:
    versions = read_csv("document-versions.csv")
    plans = {normalize_customer(r["account_ref"]): r["plan"] for r in read_csv("entitlements.csv")}
    with store.connect(Settings.from_env().db_dsn) as conn:
        tickets = conn.execute(
            "SELECT ticket_id, customer_id, category, to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD') "
            "FROM synced_tickets WHERE ticket_id = ANY(%s) ORDER BY ticket_id", (list(TRACED),)).fetchall()
    rows, unmatched = [], []
    for ticket_id, customer, category, day in tickets:
        if customer not in plans:
            unmatched.append(f"{ticket_id}: no entitlement found for {customer}")
            continue
        doc = DOC_FOR_CATEGORY[category]
        rows.append({"ticket_id": ticket_id, "customer_id": customer, "plan": plans[customer], "doc_id": doc,
                     "version": version_in_force(versions, doc, day)})
    out = LAB / "m8" / "id-map.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["ticket_id", "customer_id", "plan", "doc_id", "version"])
        w.writeheader()
        w.writerows(rows)
    print(f"mapped {len(rows)} of {len(tickets)} tickets into m8/id-map.csv")
    for line in unmatched:
        print(line)
    return 0 if len(rows) == len(tickets) == len(TRACED) else 1


if __name__ == "__main__":
    raise SystemExit(main())
