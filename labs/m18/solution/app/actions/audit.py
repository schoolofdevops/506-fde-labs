"""The audit record: one row per attempt to ask for an approval, give one, or add a note. Refusals are recorded too.

Fields: audit_id (aud-<n>), ts, actor, tenant, action, target, evidence_ids, decision (allowed, denied, replayed or
failed), reason (the error code when it was not allowed), approval_id and correlation_id. The correlation id is the
same one the log lines of that request carry, so a reviewer can go from a row to everything that happened around it.
"""
from __future__ import annotations

import psycopg

from ..identity import Actor

DECISIONS = ("allowed", "denied", "replayed", "failed")
FIELDS = ("audit_id", "ts", "actor", "tenant", "action", "target", "evidence_ids", "decision", "reason", "approval_id", "correlation_id")


def record(conn: psycopg.Connection, actor: Actor, action: str, target: str, decision: str, reason: str = "",
           approval_id: str | None = None, evidence_ids=(), correlation_id: str = "") -> str:
    """Add one row and commit it on its own, so a refusal is on record even though the action itself was rolled back."""
    n = conn.execute(
        """INSERT INTO audit_log (actor, tenant, action, target, evidence_ids, decision, reason, approval_id, correlation_id)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING n""",
        (actor.user, actor.tenant, action, target, list(evidence_ids), decision, reason, approval_id, correlation_id)).fetchone()[0]
    conn.commit()
    return f"aud-{n}"


def rows(conn: psycopg.Connection, ticket_id: str | None = None) -> list[dict]:
    """The audit records, oldest first. With a ticket id: the rows about that ticket and about its approvals."""
    cur = conn.execute(
        """SELECT 'aud-' || a.n, a.ts, a.actor, a.tenant, a.action, a.target, a.evidence_ids, a.decision, a.reason,
                  a.approval_id, a.correlation_id
           FROM audit_log a
           WHERE %(t)s::text IS NULL OR a.target = %(t)s
              OR a.target IN (SELECT 'apr-' || n FROM approvals WHERE ticket_id = %(t)s)
           ORDER BY a.n""", {"t": ticket_id})
    return [dict(zip(FIELDS, r)) for r in cur.fetchall()]
