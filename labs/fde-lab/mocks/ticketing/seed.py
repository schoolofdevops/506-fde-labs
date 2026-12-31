"""Seeded sandbox tickets for customer pack two. The same 60 tickets on every machine.

All of it is synthetic. The three tickets traced in module 4 keep their ids, customers, subjects and times
from the ticket history in the lab database. The other 57 are generated from a fixed seed.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

AS_OF = "2026-11-01T00:00:00Z"
SEED = 507
TOKEN_DEFAULT = "lab-sandbox-token-not-real"  # a placeholder for synthetic data, not a credential

# id, customer, category, subject, created, [(ts, kind, from, to), ...]
_TRACED = [
    ("TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV", "2026-10-05T08:12:00Z", [
        ("2026-10-05T09:47:00Z", "status_change", "new", "open"),
        ("2026-10-05T13:14:00Z", "status_change", "open", "resolved"),
        ("2026-10-08T13:14:00Z", "status_change", "resolved", "closed"),
    ]),
    ("TKT-48377", "CUS-2210", "login_access", "Two users locked out after single sign-on change", "2026-10-06T08:25:00Z", [
        ("2026-10-06T09:05:00Z", "status_change", "new", "open"),
        ("2026-10-06T09:38:00Z", "status_change", "open", "resolved"),
        ("2026-10-06T09:39:00Z", "reopen", "resolved", "open"),
        ("2026-10-06T09:39:00Z", "status_change", "resolved", "open"),
        ("2026-10-06T14:52:00Z", "status_change", "open", "resolved"),
        ("2026-10-09T14:52:00Z", "status_change", "resolved", "closed"),
    ]),
    ("TKT-48590", "CUS-0877", "billing", "Question about overage charge on the invoice", "2026-10-07T08:38:00Z", [
        ("2026-10-07T12:08:00Z", "status_change", "new", "open"),
        ("2026-10-07T14:40:00Z", "status_change", "open", "resolved"),
        ("2026-10-10T14:40:00Z", "status_change", "resolved", "closed"),
    ]),
]
_SUBJECTS = {
    "data_export": ["Export job stuck at 90 percent", "Scheduled export did not run", "Export file is missing columns"],
    "login_access": ["Password reset email not arriving", "Invite link expired", "Cannot add a new admin"],
    "billing": ["Invoice shows the wrong plan", "Need a copy of last month's invoice", "Tax number missing on invoice"],
    "integrations": ["Webhook calls return 401", "Sync with the CRM stopped", "Field mapping lost after update"],
    "how_to": ["How do I add a custom field", "Where do I change the report time zone", "How do I archive a project"],
    "bug_report": ["Dashboard chart shows the wrong total", "Page crashes when filtering by date", "Duplicate rows after import"],
}
_CATEGORIES = ["data_export", "data_export", "login_access", "billing", "integrations", "how_to", "bug_report"]
# final status -> the status changes that lead to it
_PATHS = {
    "new": [],
    "open": [("new", "open")],
    "pending_customer": [("new", "open"), ("open", "pending_customer")],
    "resolved": [("new", "open"), ("open", "resolved")],
    "closed": [("new", "open"), ("open", "resolved"), ("resolved", "closed")],
}
_FINAL = ["new", "open", "open", "pending_customer", "resolved", "resolved", "closed", "closed", "closed"]


def _t(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _s(d: datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def _build(tid, customer, category, subject, created, steps) -> dict:
    events = [
        {"event_id": f"TEV-{tid[4:]}-{n}", "ts": ts, "kind": kind, "from_value": a, "to_value": b}
        for n, (ts, kind, a, b) in enumerate(steps, 1)
    ]
    status = events[-1]["to_value"] if events else "new"
    return {
        "id": tid, "customer": customer, "subject": subject, "category": category, "status": status,
        "created_at": created, "modified_at": events[-1]["ts"] if events else created, "events": events,
    }


def tickets() -> list[dict]:
    """All 60 tickets, ordered by id."""
    rng = random.Random(SEED)
    out = [_build(*t[:5], t[5]) for t in _TRACED]
    for i in range(57):
        category = rng.choice(_CATEGORIES)
        final = rng.choice(_FINAL)
        created = _t("2026-10-01T06:00:00Z") + timedelta(minutes=rng.randrange(0, 30 * 24 * 60))
        steps, when = [], created
        for a, b in _PATHS[final]:
            when = when + timedelta(minutes=rng.randrange(20, 600))
            steps.append((_s(when), "status_change", a, b))
        out.append(_build(f"TKT-{44000 + i}", f"CUS-{rng.randrange(1000, 3000)}", category,
                          rng.choice(_SUBJECTS[category]), _s(created.replace(second=0)), steps))
    return sorted(out, key=lambda t: t["id"])
