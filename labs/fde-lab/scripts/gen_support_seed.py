"""Generate the synthetic ticket history for Corvane Software (schema `customer`).

Usage: uv run python scripts/gen_support_seed.py        writes db/02-seed-customer.sql

The seed is fixed, so the file is identical on every machine. All customers, tickets and times are made up.
The data holds one month of tickets (October 2026) and is frozen at AS_OF.
"""
from __future__ import annotations

import math
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SEED = 506
N_TICKETS = 6200
START = datetime(2026, 10, 1, tzinfo=timezone.utc)
END = datetime(2026, 10, 31, 23, 59, tzinfo=timezone.utc)
AS_OF = datetime(2026, 11, 1, tzinfo=timezone.utc)
UTC = timezone.utc

# category: (weight, median queue, median evidence, median reply, P(handoff count 0,1,2,3,4), P(reopen), P(no first response logged))
CATS = {
    "data_export":     (24, 130, 18, 5,  (0.88, 0.10, 0.02, 0, 0), 0.07, 0.03),
    "login_access":    (21, 70, 16, 5,   (0.86, 0.12, 0.02, 0, 0), 0.09, 0.03),
    "billing":         (19, 180, 20, 6,  (0.85, 0.13, 0.02, 0, 0), 0.08, 0.08),
    "integrations":    (14, 240, 38, 9,  (0.05, 0.15, 0.30, 0.35, 0.15), 0.08, 0.03),
    "how_to":          (11, 60, 10, 8,   (0.90, 0.09, 0.01, 0, 0), 0.05, 0.03),
    "bug_report":      (8, 300, 45, 12,  (0.60, 0.30, 0.10, 0, 0), 0.30, 0.03),
    "feature_request": (3, 500, 15, 10,  (0.92, 0.08, 0, 0, 0), 0.03, 0.03),
}
TEAMS = {
    "data_export": ["data_team"], "login_access": ["identity_team"], "billing": ["billing_ops"],
    "integrations": ["platform_team", "engineering", "partner_support"], "how_to": ["docs_team"],
    "bug_report": ["engineering", "qa"], "feature_request": ["product"],
}
SUBJECTS = {
    "data_export": ["Cannot export invoices to CSV", "Export job stuck at 90 percent", "Scheduled export did not run", "Export file is missing columns"],
    "login_access": ["Two users locked out after single sign-on change", "Password reset email not arriving", "Invite link expired", "Cannot add a new admin"],
    "billing": ["Question about overage charge on the invoice", "Invoice shows the wrong plan", "Need a copy of last month's invoice", "Tax number missing on invoice"],
    "integrations": ["Webhook calls return 401", "Sync with the CRM stopped", "API rate limit reached", "Field mapping lost after update"],
    "how_to": ["How do I add a custom field", "Where do I change the report time zone", "How do I archive a project", "How do I invite a contractor"],
    "bug_report": ["Dashboard chart shows the wrong total", "Page crashes when filtering by date", "Duplicate rows after import", "Wrong time shown on a report"],
    "feature_request": ["Please add dark mode", "Can reports be scheduled weekly", "Request: bulk edit for tags", "Request: more export formats"],
}
# (ticket, customer, category, created, queue, evidence, reply, reopen_at or None, resolved_at, closed_at) traced in module 4
TRACED = [
    ("TKT-48213", "CUS-1042", "data_export", "2026-10-05T08:12:00", 95, 22, 5, None, "2026-10-05T13:14:00", "2026-10-08T13:14:00"),
    ("TKT-48377", "CUS-2210", "login_access", "2026-10-06T08:25:00", 40, 37, 10, "2026-10-06T09:39:00", "2026-10-06T14:52:00", "2026-10-09T14:52:00"),
    ("TKT-48590", "CUS-0877", "billing", "2026-10-07T08:38:00", 210, 27, 5, None, "2026-10-07T14:40:00", "2026-10-10T14:40:00"),
]


def iso(d: datetime | None) -> str | None:
    return None if d is None else d.strftime("%Y-%m-%d %H:%M:%S+00")


def lognorm(rng: random.Random, median: float, sigma: float) -> int:
    return max(1, int(round(median * math.exp(rng.gauss(0, sigma)))))


def pick_created(rng: random.Random, limit_days: float | None = None) -> datetime:
    span = (END - START).total_seconds() if limit_days is None else limit_days * 86400
    while True:
        t = START + timedelta(seconds=rng.random() * span)
        if t.weekday() >= 5 and rng.random() > 0.3:
            continue
        if not 6 <= t.hour < 19 and rng.random() > 0.25:
            continue
        return t.replace(microsecond=0)


def build_ticket(rng, tid, cust, cat, created, queue, evid, reply, handoffs, reopen, missing_fr):
    """Return (ticket row, time row, event rows) for one ticket, cut off at AS_OF."""
    m = lambda x: timedelta(minutes=x)
    events: list[tuple[datetime, str, str, str]] = []
    t_open = created + m(queue)
    t_first = t_open + m(evid + reply)
    t = t_first
    if handoffs:
        step = (t_first - t_open) / (handoffs + 1)
        teams = TEAMS[cat]
        frm = "support_tier1"
        for i in range(handoffs):
            to = teams[rng.randrange(len(teams))]
            while to == frm:
                to = teams[rng.randrange(len(teams))] if len(teams) > 1 else "support_tier1_lead"
            events.append((t_open + step * (i + 1), "handoff", frm, to))
            frm = to
        t_first += m(lognorm(rng, 120, 0.6) * handoffs)  # each handoff adds waiting
    pend = rng.random() < 0.35
    t_resolved = t_first
    if pend:
        wait = lognorm(rng, 150, 0.7)
        events.append((t_first, "status_change", "open", "pending_customer"))
        t_resolved = t_first + m(wait)
    else:
        t_resolved = t_first + m(lognorm(rng, 20, 0.6))
    events.insert(0, (t_open, "status_change", "new", "open"))
    events.append((t_resolved, "status_change", "pending_customer" if pend else "open", "resolved"))
    if reopen:
        t_re = t_resolved + m(lognorm(rng, 300, 0.6))
        events.append((t_re, "reopen", "resolved", "open"))
        events.append((t_re, "status_change", "resolved", "open"))
        t_resolved = t_re + m(lognorm(rng, 240, 0.6))
        events.append((t_resolved, "status_change", "open", "resolved"))
    t_closed = t_resolved + m(4320)
    events.append((t_closed, "status_change", "resolved", "closed"))
    return finish(tid, cust, cat, created, queue, evid, reply, t_open, t_first, t_resolved, t_closed, events, missing_fr)


def finish(tid, cust, cat, created, queue, evid, reply, t_open, t_first, t_resolved, t_closed, events, missing_fr):
    events = sorted((e for e in events if e[0] <= AS_OF), key=lambda e: e[0])
    status = "new"
    for _, kind, _, to in events:
        if kind == "status_change":
            status = to
    first = t_first if t_first <= AS_OF else None
    resolved = t_resolved if status in ("resolved", "closed") else None
    if status in ("new",):
        queue, evid, reply = min(queue, int((AS_OF - created).total_seconds() // 60)), 0, 0
    elif first is None:
        evid, reply = min(evid, int((AS_OF - t_open).total_seconds() // 60)), 0
    if resolved is not None and missing_fr:
        first = None
    ticket = dict(ticket_id=tid, customer_id=cust, category=cat, subject=None, status=status, created_at=created,
                  first_response_at=first, resolved_at=resolved)
    time = dict(ticket_id=tid, queue_minutes=queue, evidence_minutes=evid, reply_minutes=reply)
    evs = [dict(ticket_id=tid, ts=e[0], kind=e[1], from_value=e[2], to_value=e[3]) for e in events]
    return ticket, time, evs


def generate(seed: int = SEED) -> dict:
    rng = random.Random(seed)
    names = list(CATS)
    weights = [CATS[c][0] for c in names]
    plan = []  # (cat, created, outlier)
    outliers = ["data_export"] * 6 + ["billing"] * 4 + ["login_access"] * 2 + ["integrations"] * 2
    for _ in range(N_TICKETS - len(TRACED) - len(outliers)):
        plan.append((rng.choices(names, weights)[0], pick_created(rng), False))
    for c in outliers:
        plan.append((c, pick_created(rng, 10), True))
    plan.sort(key=lambda p: p[1])
    skip = {t[0] for t in TRACED}
    ids = (f"TKT-{n:05d}" for n in range(44000, 99999) if f"TKT-{n:05d}" not in skip)
    tickets, times, events = [], [], []
    for cat, created, out in plan:
        _, med_q, med_e, med_r, hprob, p_re, p_miss = CATS[cat]
        tid = next(ids)
        cust = f"CUS-{rng.randint(1, 2400):04d}"
        queue = rng.randint(18000, 28000) if out else lognorm(rng, med_q, 0.6)
        evid, reply = lognorm(rng, med_e, 0.4), lognorm(rng, med_r, 0.4)
        handoffs = rng.choices(range(5), hprob)[0]
        t, ts, ev = build_ticket(rng, tid, cust, cat, created, queue, evid, reply, handoffs, rng.random() < p_re, rng.random() < p_miss)
        t["subject"] = rng.choice(SUBJECTS[cat])
        tickets.append(t); times.append(ts); events.extend(ev)
    for tid, cust, cat, c, q, e, r, reopen, res, closed in TRACED:
        created = datetime.fromisoformat(c).replace(tzinfo=UTC)
        t_open = created + timedelta(minutes=q)
        t_res, t_closed = (datetime.fromisoformat(x).replace(tzinfo=UTC) for x in (res, closed))
        evs = [(t_open, "status_change", "new", "open"), (t_res, "status_change", "open", "resolved"), (t_closed, "status_change", "resolved", "closed")]
        t_first = t_open + timedelta(minutes=e + r)
        if reopen:
            t_first = datetime.fromisoformat("2026-10-06T09:38:00").replace(tzinfo=UTC)
            t_re = datetime.fromisoformat(reopen).replace(tzinfo=UTC)
            evs = [(t_open, "status_change", "new", "open"), (t_first, "status_change", "open", "resolved"),
                   (t_re, "reopen", "resolved", "open"), (t_re, "status_change", "resolved", "open"),
                   (t_res, "status_change", "open", "resolved"), (t_closed, "status_change", "resolved", "closed")]
        t, ts, ev = finish(tid, cust, cat, created, q, e, r, t_open, t_first, t_res, t_closed, evs, False)
        t["subject"] = {"TKT-48213": SUBJECTS["data_export"][0], "TKT-48377": SUBJECTS["login_access"][0], "TKT-48590": SUBJECTS["billing"][0]}[tid]
        tickets.append(t); times.append(ts); events.extend(ev)
    tickets.sort(key=lambda r: (r["created_at"], r["ticket_id"]))
    events.sort(key=lambda e: (e["ts"], e["ticket_id"], e["kind"] != "reopen"))
    for i, e in enumerate(events, 1):
        e["event_id"] = i
    times.sort(key=lambda r: r["ticket_id"])
    return {"tickets": tickets, "ticket_events": events, "time_spent": times}


def _row(vals) -> str:
    return "\t".join("\\N" if v is None else (iso(v) if isinstance(v, datetime) else str(v)) for v in vals)


def render_sql(data: dict) -> str:
    out = ["-- Synthetic ticket history for Corvane Software. Generated by scripts/gen_support_seed.py (seed %d). Do not edit." % SEED,
           "SET search_path = customer;", ""]
    cols = {
        "tickets": ("ticket_id", "customer_id", "category", "subject", "status", "created_at", "first_response_at", "resolved_at"),
        "ticket_events": ("event_id", "ticket_id", "ts", "kind", "from_value", "to_value"),
        "time_spent": ("ticket_id", "queue_minutes", "evidence_minutes", "reply_minutes"),
    }
    for table, names in cols.items():
        out.append(f"COPY customer.{table} ({', '.join(names)}) FROM stdin;")
        out.extend(_row([r[n] for n in names]) for r in data[table])
        out.append("\\.")
        out.append("")
    return "\n".join(out)


def main() -> int:
    path = Path(__file__).resolve().parent.parent / "db" / "02-seed-customer.sql"
    path.write_text(render_sql(generate()), encoding="utf-8")
    print(f"wrote {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
