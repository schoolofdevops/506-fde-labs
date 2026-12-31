"""What the app can do for a caller, whatever the caller speaks.

A Session is one caller (an actor) with a database connection and the connector. Its methods are the whole of the
business logic's surface: list and run the read tools, ask for an approval, give one, add a note, read the audit
records. The REST routes (api.py), an MCP server and the command line are thin layers over the same methods, so a
rule written once holds on every interface. Every method returns plain data (dicts and lists) or raises AppError.
"""
from __future__ import annotations

import os
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from ..authz import gate, rules
from ..connector import store as ticket_store
from ..connector.source import TicketSource
from ..errors import AppError
from ..evidence import store
from ..identity import Actor, actor_named
from ..logs import JsonLog
from ..settings import Settings
from . import approvals, audit, note, tools


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _text(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


class Session:
    def __init__(self, conn, source, actor: Actor, cfg: Settings, log: JsonLog | None = None, correlation_id: str = "", clock=utc_now):
        self.conn, self.source, self.actor, self.cfg, self.log = conn, source, actor, cfg, log
        self.correlation_id, self.clock = correlation_id or uuid.uuid4().hex[:12], clock

    def _log(self, event: str, **fields) -> None:
        if self.log is not None:
            self.log.write(event, correlation_id=self.correlation_id, actor=self.actor.user, **fields)

    # --- read tools ---------------------------------------------------------------------------------------

    def list_tools(self) -> list[dict]:
        return tools.described()

    def call_tool(self, name: str, arguments: dict) -> list[dict]:
        """Run one read tool for the ticket the caller names. A refused request is invalid_argument (400)."""
        working_on = arguments.get("ticket_id") if isinstance(arguments, dict) else None
        if isinstance(working_on, str) and tools.TICKET_ID.match(working_on):  # module 14: before anything is looked up
            ticket = store.ticket(self.conn, working_on)
            gate.authorize(self.conn, self.actor, "read_tool", working_on, ticket["customer_id"] if ticket else None, self.correlation_id)
        try:
            found = tools.call(self.conn, name, arguments, working_on, _text(self.clock()), rules.audiences(self.actor))
        except tools.ToolRefused as e:
            self._log("tool_call", tool=name, refused=str(e))
            raise AppError(400, "invalid_argument", str(e))
        self._log("tool_call", tool=name, ticket_id=working_on, found=len(found))
        return found

    # --- the write action and its approval ----------------------------------------------------------------

    def request_approval(self, ticket_id, body, action: str = note.ACTION) -> dict:
        try:
            note.validate(ticket_id, body, "key-not-needed-yet", [])
            ticket = store.ticket(self.conn, ticket_id)
            gate.authorize(self.conn, self.actor, "request_approval", ticket_id, ticket["customer_id"] if ticket else None, self.correlation_id, record=False)
            made = approvals.request(self.conn, self.actor, action, ticket_id, body, self.clock(), self.cfg.approval_ttl_seconds)
            self.conn.commit()
        except AppError as e:
            self.conn.rollback()
            audit.record(self.conn, self.actor, "request_approval", str(ticket_id), "denied", e.code, correlation_id=self.correlation_id)
            raise
        audit.record(self.conn, self.actor, "request_approval", ticket_id, "allowed", approval_id=made["approval_id"], correlation_id=self.correlation_id)
        self._log("action", action="request_approval", ticket_id=ticket_id, approval_id=made["approval_id"])
        return approvals.shown(made, self.clock())

    def approve(self, approval_id: str) -> dict:
        try:
            gate.authorize_user(self.conn, self.actor, "approve", self.correlation_id, record=False)
            given = approvals.approve(self.conn, self.actor, approval_id, self.clock())
            self.conn.commit()
        except AppError as e:
            self.conn.rollback()
            audit.record(self.conn, self.actor, "approve", str(approval_id), "denied", e.code, approval_id=str(approval_id), correlation_id=self.correlation_id)
            raise
        audit.record(self.conn, self.actor, "approve", approval_id, "allowed", approval_id=approval_id, correlation_id=self.correlation_id)
        self._log("action", action="approve", approval_id=approval_id)
        return approvals.shown(given, self.clock())

    def approvals(self, ticket_id: str | None = None) -> list[dict]:
        return [approvals.shown(a, self.clock()) for a in approvals.for_ticket(self.conn, ticket_id)]

    def add_note(self, ticket_id, body, approval_id=None, idempotency_key=None, evidence_ids=()) -> dict:
        try:
            result = note.add_note(self.conn, self.source, self.actor, ticket_id, body, approval_id, idempotency_key, self.clock(),
                                   evidence_ids or (), self.correlation_id)
        except AppError as e:
            self._log("action", action=note.ACTION, ticket_id=str(ticket_id), decision="denied" if e.status != 502 else "failed", reason=e.code)
            raise
        self._log("action", action=note.ACTION, ticket_id=ticket_id, decision="replayed" if result["replayed"] else "allowed",
                  note_id=result["note_id"], approval_id=result["approval_id"])
        return result

    def sandbox_notes(self, ticket_id: str) -> list[dict]:
        return self.source.notes(ticket_id, self.correlation_id)

    def audit(self, ticket_id: str | None = None) -> list[dict]:
        if not rules.may_read_audit(self.actor):  # module 14
            raise AppError(403, "permission_denied", "only a security reviewer or an administrator can read the audit records")
        return [{**r, "ts": _text(r["ts"].astimezone(timezone.utc))} for r in audit.rows(self.conn, ticket_id)]


@contextmanager
def session(user: str | None = None, cfg: Settings | None = None):
    """A Session for code that is not a web request: the command line and an MCP server.

    The user comes from the argument, or from the environment variable LAB_USER, or is tomas. Identity is synthetic.
    """
    cfg = cfg or Settings.from_env()
    log = JsonLog(cfg.log_file, echo=False)  # the file only: this caller's own output must stay clean
    conn = ticket_store.connect(cfg.db_dsn)
    try:
        yield Session(conn, TicketSource(cfg, log), actor_named(user or os.environ.get("LAB_USER", "tomas")), cfg, log)
    finally:
        conn.close()
