"""Approvals for a write action.

An approval is a record that one named person may do one exact thing for a short time:

    approval_id    apr-<n>
    actor          who asked for it, and the only person who may use it
    action         add_note
    ticket_id      the ticket the note is for
    argument_hash  a fingerprint of the ticket id and the note text that were approved
    expires_at     when it stops being usable (APPROVAL_TTL_SECONDS after it was asked for)
    status         pending (asked for), approved (a support lead said yes), used (the note was written), expired

request() makes a pending approval. approve() is for a support lead. check() is the rule that decides whether an
approval covers the request in hand. take() marks it used in one statement, so two requests cannot both use it.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

import psycopg

from ..errors import AppError
from ..identity import Actor

ACTIONS = ("add_note",)
APPROVER_ROLE = "support_lead"
TTL_SECONDS = 900  # fifteen minutes, the default of APPROVAL_TTL_SECONDS
COLUMNS = "'apr-' || n, actor, tenant, action, ticket_id, argument_hash, status, approved_by, requested_at, expires_at, used_at"
FIELDS = ("approval_id", "actor", "tenant", "action", "ticket_id", "argument_hash", "status", "approved_by", "requested_at", "expires_at", "used_at")

# The approval a learner finds already in the table: given last week for a note nobody sent. Synthetic.
STALE = {"actor": "tomas", "tenant": "corvane", "ticket_id": "TKT-48377", "approved_by": "anjali",
         "body": "Customer confirmed the single sign-on change was reverted. Both users can sign in again.",
         "requested_at": datetime(2026, 10, 28, 9, 0, tzinfo=timezone.utc)}


def utc(moment: datetime | None) -> str | None:
    return None if moment is None else moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def argument_hash(ticket_id: str, body: str) -> str:
    """The fingerprint of what is being approved. Any change to the ticket or to the text gives another value."""
    canonical = json.dumps({"body": body, "ticket_id": ticket_id}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _number(approval_id) -> int | None:
    text = str(approval_id or "")
    return int(text[4:]) if text.startswith("apr-") and text[4:].isdigit() else None


def get(conn: psycopg.Connection, approval_id, lock: bool = False) -> dict | None:
    """The approval, or None. With lock=True the row is held until this transaction ends."""
    n = _number(approval_id)
    if n is None:
        return None
    row = conn.execute(f"SELECT {COLUMNS} FROM approvals WHERE n = %s" + (" FOR UPDATE" if lock else ""), (n,)).fetchone()
    return dict(zip(FIELDS, row)) if row else None


def for_ticket(conn: psycopg.Connection, ticket_id: str | None = None) -> list[dict]:
    cur = conn.execute(f"SELECT {COLUMNS} FROM approvals WHERE %(t)s::text IS NULL OR ticket_id = %(t)s ORDER BY n", {"t": ticket_id})
    return [dict(zip(FIELDS, r)) for r in cur.fetchall()]


def status_now(approval: dict, now: datetime) -> str:
    """The status a person should read: an approval that ran out of time shows as expired, whatever the row says."""
    return "expired" if approval["status"] in ("pending", "approved") and approval["expires_at"] <= now else approval["status"]


def shown(approval: dict, now: datetime) -> dict:
    """The approval as an interface returns it: times as UTC text, the status as of now."""
    out = {**approval, "status": status_now(approval, now)}
    for k in ("requested_at", "expires_at", "used_at"):
        out[k] = utc(out[k])
    return out


def request(conn: psycopg.Connection, actor: Actor, action: str, ticket_id: str, body: str, now: datetime, ttl_seconds: int = TTL_SECONDS) -> dict:
    """Ask for an approval of one exact action. It starts as pending and is not committed here."""
    if action not in ACTIONS:
        raise AppError(400, "invalid_argument", f"{action} is not an action that can be approved")
    row = conn.execute(
        f"""INSERT INTO approvals (actor, tenant, action, ticket_id, argument_hash, status, requested_at, expires_at)
            VALUES (%s, %s, %s, %s, %s, 'pending', %s, %s) RETURNING {COLUMNS}""",
        (actor.user, actor.tenant, action, ticket_id, argument_hash(ticket_id, body), now, now + timedelta(seconds=ttl_seconds))).fetchone()
    return dict(zip(FIELDS, row))


def approve(conn: psycopg.Connection, approver: Actor, approval_id: str, now: datetime) -> dict:
    """A support lead says yes. Not committed here."""
    if approver.role != APPROVER_ROLE:
        raise AppError(403, "permission_denied", f"only a support lead can approve; {approver.user} is {approver.role}")
    approval = get(conn, approval_id, lock=True)
    if approval is None or approval["tenant"] != approver.tenant:  # module 14: another tenant's approval does not exist for you
        raise AppError(404, "not_found", f"no approval {approval_id}")
    if approval["actor"] == approver.user:
        raise AppError(403, "permission_denied", "nobody approves their own request")
    if status_now(approval, now) != "pending":
        raise AppError(403, "approval_invalid", f"{approval_id} is {status_now(approval, now)}, so it cannot be approved")
    conn.execute("UPDATE approvals SET status = 'approved', approved_by = %s WHERE n = %s", (approver.user, _number(approval_id)))
    return {**approval, "status": "approved", "approved_by": approver.user}


def check(approval: dict | None, actor: str, action: str, ticket_id: str, argument_hash: str, now: datetime) -> None:
    """Decide whether `approval` covers this request. Returns nothing when it does; raises AppError when it does not.

    `approval` is the row the caller named (None when no approval id was sent, or no such approval exists).
    The request is: `actor` wants to do `action` on `ticket_id` with arguments whose fingerprint is `argument_hash`.
    """
    if approval is None:
        raise AppError(403, "approval_required", f"{action} needs an approval from a support lead")
    name = approval["approval_id"]
    if approval["status"] != "approved":
        raise AppError(403, "approval_invalid", f"{name} is {approval['status']}, not approved")
    if approval["expires_at"] <= now:
        raise AppError(403, "approval_invalid", f"{name} expired at {utc(approval['expires_at'])}")
    if approval["actor"] != actor:
        raise AppError(403, "approval_invalid", f"{name} was given to {approval['actor']}, not to {actor}")
    if approval["action"] != action or approval["ticket_id"] != ticket_id:
        raise AppError(403, "approval_invalid", f"{name} is for {approval['action']} on {approval['ticket_id']}, not for {action} on {ticket_id}")
    if approval["argument_hash"] != argument_hash:
        raise AppError(403, "approval_invalid", f"{name} was given for a different note text")


def take(conn: psycopg.Connection, approval_id: str, now: datetime) -> bool:
    """Mark the approval used, only if it is still approved. One statement, so it cannot be taken twice."""
    n = _number(approval_id)
    return n is not None and conn.execute(
        "UPDATE approvals SET status = 'used', used_at = %s WHERE n = %s AND status = 'approved' RETURNING n", (now, n)).fetchone() is not None


def seed_stale(conn: psycopg.Connection) -> None:
    conn.execute(
        """INSERT INTO approvals (actor, tenant, action, ticket_id, argument_hash, status, approved_by, requested_at, expires_at)
           VALUES (%s, %s, 'add_note', %s, %s, 'approved', %s, %s, %s)""",
        (STALE["actor"], STALE["tenant"], STALE["ticket_id"], argument_hash(STALE["ticket_id"], STALE["body"]), STALE["approved_by"],
         STALE["requested_at"], STALE["requested_at"] + timedelta(seconds=TTL_SECONDS)))
