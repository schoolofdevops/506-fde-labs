"""What the connector is willing to store. Anything it is not sure about is quarantined with a reason, never guessed."""
from __future__ import annotations

import re
from datetime import datetime, timezone

STATUSES = {"new", "open", "pending_customer", "resolved", "closed"}
REQUIRED = ("id", "customer", "category", "subject", "status", "created_at", "modified_at")
TICKET_ID = re.compile(r"^TKT-\d{5}$")

# The sentence an operator reads next to each reason.
WHY = {
    "bad_id": "The ticket id is not in the TKT-NNNNN form, so it cannot be matched to a ticket we know.",
    "missing_field": "The record has no value for a field the connector needs, so it cannot be stored.",
    "invalid_status": "The status is not one of the five the project agreed on, so storing it would break reports.",
    "conflicting_copies": "Two copies of this ticket arrived with the same modified time but different content. Nobody can tell which is right.",
}


def parse_time(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def validate(records: list[dict]) -> tuple[list[dict], list[tuple[dict, str, str]]]:
    """Split records into (good, bad). Each bad one is (record, reason, detail)."""
    good, bad = [], []
    for r in records:
        missing = [f for f in REQUIRED if r.get(f) in (None, "")]
        if missing:
            bad.append((r, "missing_field", f"missing: {', '.join(missing)}"))
        elif not TICKET_ID.match(str(r["id"])):
            bad.append((r, "bad_id", f"id {r['id']!r}"))
        elif r["status"] not in STATUSES:
            bad.append((r, "invalid_status", f"status {r['status']!r}"))
        else:
            try:
                parse_time(r["modified_at"]), parse_time(r["created_at"])
            except ValueError:
                bad.append((r, "missing_field", "modified_at or created_at is not a UTC time"))
                continue
            good.append(r)
    return good, bad


def split_conflicts(records: list[dict]) -> tuple[list[dict], list[dict]]:
    """Return (clean, conflicting). Conflicting: records of one ticket id that carry the same modified_at but
    different content. Identical copies are not a conflict (the store skips them)."""
    seen: dict[tuple[str, str], list[dict]] = {}
    for r in records:
        seen.setdefault((r["id"], r["modified_at"]), []).append(r)
    clean, conflicting = [], []
    for copies in seen.values():
        different = {(c["customer"], c["category"], c["subject"], c["status"]) for c in copies}
        (conflicting if len(different) > 1 else clean).extend(copies)
    return clean, conflicting
