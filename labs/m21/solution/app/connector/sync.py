"""One sync run: read, check, store, count. Builds the report the operator reads."""
from __future__ import annotations

import uuid
from collections import Counter
from datetime import datetime, timezone

import psycopg

from ..logs import JsonLog
from ..observe import tracing
from . import rules, store
from .source import TicketSource

EXPECTED_FIELDS = set(rules.REQUIRED)


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_run_id() -> str:
    return "run-" + uuid.uuid4().hex[:8]


def schema_drift(records: list[dict]) -> dict:
    """Fields the connector expects but some record lacks, and fields it has never heard of."""
    seen = set().union(*(r.keys() for r in records)) if records else set()
    lacking = {f for f in EXPECTED_FIELDS if any(f not in r for r in records)}
    return {"missing": sorted(lacking), "new": sorted(seen - EXPECTED_FIELDS - {"events"})}


def run_sync(source: TicketSource, conn: psycopg.Connection, log: JsonLog, full: bool = False, run_id: str | None = None) -> dict:
    """One sync run. Module 16: the run is one span, and its run id is the correlation id of everything inside it."""
    run_id = run_id or new_run_id()
    token = tracing.bind(run_id)
    try:
        with tracing.span("connector sync", "connector", attributes={"fde.sync.mode": "full" if full else "incremental"}):
            report = _run_sync(source, conn, log, full, run_id)
            tracing.annotate({"fde.sync.records": report["source_count"], "fde.sync.stored": report["synced"]})
            return report
    finally:
        tracing.unbind(token)


def _run_sync(source: TicketSource, conn: psycopg.Connection, log: JsonLog, full: bool, run_id: str) -> dict:
    started = now_utc()
    since = None if full else store.get_position(conn)
    mode = "full" if full else "incremental"
    log.write("sync_started", correlation_id=run_id, run_id=run_id, mode=mode, since=since, actor="svc-sync")

    records = source.read_all(since=since, correlation_id=run_id)  # nothing is written until the whole read worked
    good, bad = rules.validate(records)
    clean, conflicting = rules.split_conflicts(good)
    held = [(r, reason, detail) for r, reason, detail in bad] + [(r, "conflicting_copies", f"id {r['id']} status {r['status']!r}") for r in conflicting]

    with tracing.db("sync.store_tickets"):
        outcomes = Counter(store.save_ticket(conn, r, run_id) for r in clean)
        for r, reason, detail in held:
            store.quarantine(conn, run_id, r, reason, detail)
        store.confirm_seen(conn, [r["id"] for r in clean])  # module 17: a copy confirmed against the source is fresh
        if clean:
            store.set_position(conn, max(r["modified_at"] for r in clean), run_id)

    report = {
        "run_id": run_id,
        "mode": mode,
        "since": since,
        "source_count": len(records),
        "synced": outcomes["inserted"] + outcomes["updated"],
        "inserted": outcomes["inserted"],
        "updated": outcomes["updated"],
        "skipped_duplicate": outcomes["skipped"],
        "quarantined": len(held),
        "by_reason": dict(sorted(Counter(reason for _, reason, _ in held).items())),
        "pages": source.stats.pages,
        "retries": source.stats.retries,
        "schema": schema_drift(records),
        "finished_at": now_utc(),
    }
    report["balanced"] = report["source_count"] == report["synced"] + report["skipped_duplicate"] + report["quarantined"]
    store.save_run(conn, report, started)
    conn.commit()
    log.write("sync_finished", correlation_id=run_id, run_id=run_id, **{k: report[k] for k in ("source_count", "synced", "skipped_duplicate", "quarantined", "balanced")})
    return report
