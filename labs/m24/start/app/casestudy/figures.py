"""The two counted figures, the simulated figure and the outcomes file. Pure: seeded rows in, text out. Whole numbers only, rounded half up.

A simulated outcome here is one counted figure and one assumption: "if the agent had flagged `earlier_flag_share_percent` percent of them one reorder
cycle earlier, this many would have been avoided". Nobody measured it at a customer, and the outcomes file says so on every row.
"""
from __future__ import annotations

import csv
import io
import re

from ..practical import accept

KEY = "earlier_flag_share_percent"
STOCKOUT = "stockout item-days"
EXPEDITED = "expedited purchase orders"
OUTCOME_HEADER = ("measure", "before", "after", "target", "basis", "assumption")
SNAPSHOT_HEADER = ("snapshot_id", "item_id", "date", "on_hand")
ORDER_HEADER = ("po_id", "item_id", "supplier", "status", "qty", "unit", "promised_date", "expedited", "updated_at")


def stockout_item_days(rows) -> int:
    """One part with a warehouse count of zero on one day. Works on seeded numbers and on text read from a CSV file."""
    return sum(1 for r in rows if str(r["on_hand"]).strip() == "0")


def expedited_orders(rows) -> int:
    """Distinct purchase orders marked expedited (True, yes or 1)."""
    return len({r["po_id"] for r in rows if str(r["expedited"]).strip().lower() in ("true", "yes", "1")})


def avoided(before: int, percent) -> int:
    if not isinstance(percent, int) or isinstance(percent, bool) or not 0 <= percent <= 100:
        raise ValueError(f"the assumption must be a whole number from 0 to 100, not {percent!r}")
    return (before * percent + 50) // 100


def simulated_after(before: int, percent) -> int:
    return before - avoided(before, percent)


def target_from(acceptance_text: str):
    """The figure after `at most` or `no more than` in the Pass condition of an acceptance test, or None."""
    condition = accept.sections(acceptance_text).get("pass condition", "")
    m = re.search(r"(?:at most|no more than)\s+(\d[\d,]*)", condition, re.I)
    return int(m.group(1).replace(",", "")) if m else None


def outcome_rows(snapshots, orders, percent, target) -> list[dict]:
    label = f"{KEY} = {percent}"
    out = []
    for name, before, shown in ((STOCKOUT, stockout_item_days(snapshots), "-" if target is None else str(target)), (EXPEDITED, expedited_orders(orders), "-")):
        out.append({"measure": name, "before": before, "after": simulated_after(before, percent), "target": shown, "basis": "simulated", "assumption": label})
    return out


def _csv(header, rows) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    for r in rows:
        w.writerow([r[h] for h in header])
    return buf.getvalue()


def to_csv(rows) -> str:
    return _csv(OUTCOME_HEADER, rows)


def from_csv(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def snapshots_csv(snapshots) -> str:
    return _csv(SNAPSHOT_HEADER, snapshots)


def orders_csv(orders) -> str:
    return _csv(ORDER_HEADER, [{**o, "expedited": "yes" if o["expedited"] else "no"} for o in orders])


def compare(rows: list[dict], snapshots_text: str, orders_text: str, percent) -> list[str]:
    """What the figures of outcomes.csv say against what the data files give. An empty list means they agree."""
    counted = {STOCKOUT: stockout_item_days(from_csv(snapshots_text)), EXPEDITED: expedited_orders(from_csv(orders_text))}
    by_measure = {r["measure"]: r for r in rows}
    problems = []
    for name, before in counted.items():
        row = by_measure.get(name)
        if row is None:
            problems.append(f"outcomes.csv has no row for {name}")
            continue
        if str(row["before"]).strip() != str(before):
            problems.append(f"{name}: outcomes.csv says before {row['before']}, the data files give {before}")
        after = simulated_after(before, percent)
        if str(row["after"]).strip() != str(after):
            problems.append(f"{name}: outcomes.csv says after {row['after']}, the data files and the assumption give {after}")
    return problems
