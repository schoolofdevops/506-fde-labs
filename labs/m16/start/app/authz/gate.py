"""The gate: the one place that asks the rules before the application reads or writes for a caller.

Page, REST routes and command line all call it before they fetch or change anything, so a rule written once holds on every
interface and nothing a model returns is ever asked. A refusal leaves an audit record (unless the caller records it itself)
and raises AppError. When the revocation list cannot be read, nobody is let in: the gate fails closed.
"""
from __future__ import annotations

import psycopg

from ..actions import audit
from ..errors import AppError
from ..identity import Actor
from . import data, rules, tenants

STATUS = {"not_found": 404, "permission_denied": 403}
UNREADABLE = "the access list could not be read, so nothing was allowed"


def _code(conn, actor: Actor, tenant: str | None) -> str | None:
    try:
        return rules.refusal(actor, tenant, data.is_revoked(conn, actor.user))
    except psycopg.Error:
        raise AppError(502, "source_unavailable", UNREADABLE)


def _refuse(conn, actor: Actor, action: str, target: str, code: str, message: str, correlation_id: str, record: bool):
    if record:
        try:
            audit.record(conn, actor, action, target, "denied", code, correlation_id=correlation_id)
        except psycopg.Error:
            raise AppError(502, "source_unavailable", UNREADABLE)
    raise AppError(STATUS[code], code, message)


def authorize(conn, actor: Actor, action: str, ticket_id: str, customer_id: str | None, correlation_id: str = "", record: bool = True) -> None:
    """Allow, or refuse. `customer_id` is the customer on the ticket, None when the ticket is unknown."""
    code = _code(conn, actor, tenants.of(customer_id))
    if code is None:
        return
    message = f"no ticket {ticket_id}" if code == "not_found" else f"access for {actor.user} was revoked"
    _refuse(conn, actor, action, ticket_id, code, message, correlation_id, record)


def authorize_user(conn, actor: Actor, action: str, correlation_id: str = "", record: bool = True) -> None:
    """For a request that names no ticket (the list, an approval): only the revocation list matters."""
    code = _code(conn, actor, actor.tenant)
    if code is None:
        return
    _refuse(conn, actor, action, "-", code, f"access for {actor.user} was revoked", correlation_id, record)
