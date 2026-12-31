"""The one write action: add a note to a ticket in the ticketing system.

add_note() runs these steps in this order, and the order matters:

1. validate    the ticket id, the text and the idempotency key are well formed            (invalid_argument)
2. previous    was this exact request already carried out? Then answer with the first result and write nothing.
               The same key with different arguments is a mistake by the caller.         (idempotency_conflict)
3. approval    the approval named in the request covers it (approvals.check)             (approval_required, approval_invalid)
4. write       one call to the ticketing system through the connector                    (source_unavailable)
5. record      in one transaction: remember the result under the key and mark the approval used

Every attempt leaves an audit record, whether it was allowed, denied, replayed or failed.
"""
from __future__ import annotations

import re
from datetime import datetime

import psycopg
from psycopg.types.json import Jsonb

from ..connector.source import NoSuchTicket, SourceUnavailable
from ..authz import gate
from ..errors import AppError
from ..evidence import store
from ..identity import Actor
from . import approvals, audit

ACTION = "add_note"
MAX_NOTE = 2000
TICKET_ID = re.compile(r"^TKT-\d{5}$")
KEY = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
EVIDENCE_ID = re.compile(r"^ev-[a-z]+-\d+$")


def validate(ticket_id, body, idempotency_key, evidence_ids) -> None:
    if not isinstance(ticket_id, str) or not TICKET_ID.match(ticket_id):
        raise AppError(400, "invalid_argument", "ticket_id must be a ticket id such as TKT-48213")
    if not isinstance(body, str) or not body.strip() or len(body) > MAX_NOTE:
        raise AppError(400, "invalid_argument", f"body must be text of 1 to {MAX_NOTE} characters")
    if not isinstance(idempotency_key, str) or not KEY.match(idempotency_key):
        raise AppError(400, "invalid_argument", "an idempotency key of 8 to 64 letters, digits, dots, dashes or underscores is required")
    if not isinstance(evidence_ids, (list, tuple)) or not all(isinstance(e, str) and EVIDENCE_ID.match(e) for e in evidence_ids):
        raise AppError(400, "invalid_argument", "evidence_ids must be a list of evidence ids such as ev-documents-1")


def remembered(conn: psycopg.Connection, idempotency_key: str) -> dict | None:
    """The row saved for this key when its note was written: {argument_hash, result}, or None."""
    row = conn.execute("SELECT argument_hash, result FROM note_actions WHERE idempotency_key = %s", (idempotency_key,)).fetchone()
    return {"argument_hash": row[0], "result": row[1]} if row else None


def previous(conn: psycopg.Connection, idempotency_key: str, argument_hash: str) -> dict | None:
    """Was this request already carried out? Return its first result, or None when the key is new.

    The same key with a different argument_hash is not a retry: raise idempotency_conflict (409).
    """
    row = remembered(conn, idempotency_key)
    if row is None:
        return None
    if row["argument_hash"] != argument_hash:
        raise AppError(409, "idempotency_conflict", f"the key {idempotency_key} was already used for a different note")
    return row["result"]


def already_there(source, ticket_id: str, idempotency_key: str, correlation_id: str) -> dict | None:
    """Did an earlier try write this note although we never heard the answer? Return that note, or None.

    The ticketing system keeps the key with each note as its external_ref, so the note can be found again.
    """
    return source.find_note(ticket_id, idempotency_key, correlation_id)


def add_note(conn: psycopg.Connection, source, actor: Actor, ticket_id: str, body: str, approval_id: str | None,
             idempotency_key: str, now: datetime, evidence_ids=(), correlation_id: str = "") -> dict:
    """Add the note, or raise AppError. The result has `replayed` true when it is the answer to an earlier request."""
    target = ticket_id if isinstance(ticket_id, str) and TICKET_ID.match(ticket_id) else "-"
    seen = dict(actor=actor, action=ACTION, target=target, approval_id=approval_id, correlation_id=correlation_id,
                evidence_ids=evidence_ids if isinstance(evidence_ids, (list, tuple)) else ())
    try:
        validate(ticket_id, body, idempotency_key, evidence_ids)
        ticket = store.ticket(conn, ticket_id)  # module 14: authorization comes before everything else, a replay included
        gate.authorize(conn, actor, ACTION, ticket_id, ticket["customer_id"] if ticket else None, correlation_id, record=False)
        fingerprint = approvals.argument_hash(ticket_id, body)
        earlier = previous(conn, idempotency_key, fingerprint)
        if earlier is not None:
            audit.record(conn, decision="replayed", **{**seen, "approval_id": earlier.get("approval_id")})
            return {**earlier, "replayed": True}
        approval = approvals.get(conn, approval_id, lock=True)
        approvals.check(approval, actor.user, ACTION, ticket_id, fingerprint, now)
        try:
            written = already_there(source, ticket_id, idempotency_key, correlation_id) or \
                source.add_note(ticket_id, body, idempotency_key, actor.user, correlation_id)
        except NoSuchTicket:
            raise AppError(404, "not_found", f"the ticketing system has no ticket {ticket_id}")
        result = {"note_id": written["id"], "ticket_id": ticket_id, "approval_id": approval["approval_id"] if approval else None,
                  "idempotency_key": idempotency_key, "written_at": written["created_at"]}
        conn.execute("""INSERT INTO note_actions (idempotency_key, argument_hash, ticket_id, actor, approval_id, result)
                        VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (idempotency_key) DO NOTHING""",
                     (idempotency_key, fingerprint, ticket_id, actor.user, result["approval_id"], Jsonb(result)))
        if approval:
            approvals.take(conn, approval["approval_id"], now)
        conn.commit()
        audit.record(conn, decision="allowed", **{**seen, "approval_id": result["approval_id"]})
        return {**result, "replayed": False}
    except AppError as e:
        conn.rollback()
        audit.record(conn, decision="denied", reason=e.code, **seen)
        raise
    except SourceUnavailable as e:
        conn.rollback()
        audit.record(conn, decision="failed", reason="source_unavailable", **seen)
        raise AppError(502, "source_unavailable", str(e))
