"""Map one record from a source into the canonical record, using the source's profile. A pure function: no database, no network.

The canonical record has the same seven fields whatever the source: id, title, status, kind, account, created_at, modified_at.
Times are UTC text, `YYYY-MM-DDTHH:MM:SSZ`.

map_record(record, profile)  ->  (canonical, None)  or  (None, (reason, detail))
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from .profile import Profile

UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def parse_time(text, time_format: str) -> str:
    """The time as UTC text. `utc_z`: the text already ends in Z. `iso_offset`: the text carries its own offset (`+08:00`, or Z); one with no
    offset is refused, because a time with no zone has no single meaning. Raises ValueError when the text cannot be read."""
    if time_format == "utc_z":
        return datetime.strptime(str(text), UTC_FORMAT).replace(tzinfo=timezone.utc).strftime(UTC_FORMAT)
    if time_format == "iso_offset":
        moment = datetime.fromisoformat(str(text))
        if moment.tzinfo is None:
            raise ValueError("no offset")
        return moment.astimezone(timezone.utc).strftime(UTC_FORMAT)
    raise ValueError(f"unknown time format {time_format!r}")


def map_record(record: dict, profile: Profile) -> tuple[dict | None, tuple[str, str] | None]:
    """The canonical record, or the reason this one is held back: `missing_field`, `bad_id`, `invalid_status` or `bad_time`, with a detail.

    This is the function as it was written for Corvane. It never looks at `profile`: the field names, the id form, the five statuses and the
    time format are all Corvane's, written into the code. Replace each one with what the profile says, in this order:
    1. Every field in `profile.required` has a value (not None, not empty). Otherwise `missing_field`, detail `missing: ` and the names.
    2. The id (the field `profile.id_field`) matches `profile.id_re`. Otherwise `bad_id`, detail `id ` and the value as `repr` shows it.
    3. The status (the field `profile.status_field`) is one of `profile.statuses`. Otherwise `invalid_status`, detail `status ` and the value.
    4. The time (`profile.time_field`) and the creation time (`profile.created_field`, or the same time when that is empty) read with
       `parse_time(..., profile.time_format)`. Otherwise `bad_time`.
    Then build the record: title from `profile.title_field`, kind from `profile.kind_field`, account from `profile.account_field` (empty text when
    the profile names no such field), the id, the status and the two UTC times.
    """
    missing = [f for f in ("id", "customer", "category", "subject", "status", "created_at", "modified_at") if record.get(f) in (None, "")]
    if missing:
        return None, ("missing_field", "missing: " + ", ".join(missing))
    if not re.match(r"^TKT-\d{5}$", str(record["id"])):
        return None, ("bad_id", f"id {record['id']!r}")
    if record["status"] not in ("new", "open", "pending_customer", "resolved", "closed"):
        return None, ("invalid_status", f"status {record['status']!r}")
    try:
        modified = parse_time(record["modified_at"], "utc_z")
        created = parse_time(record["created_at"], "utc_z")
    except (ValueError, TypeError):
        return None, ("bad_time", "modified_at is not a time written as utc_z")
    return {"id": str(record["id"]), "title": str(record["subject"]), "status": record["status"], "kind": str(record["category"]),
            "account": str(record["customer"]), "created_at": created, "modified_at": modified}, None
