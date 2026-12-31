"""The authorization rules. Pure functions: no database, no request and no model, so they can be tested with nothing running.

Whatever a model says, and whatever a document says to the model, these rules decide what a caller may read and write.
The gate (gate.py) asks them before the page, the REST routes or the command line fetch or change anything.
"""
from __future__ import annotations

from ..identity import Actor

RESTRICTED_ROLES = ("support_lead", "admin", "security_reviewer")  # may be shown articles marked restricted
AUDIT_ROLES = ("security_reviewer", "admin")                        # may read the audit records


def refusal(actor: Actor, ticket_tenant: str | None, revoked: bool) -> str | None:
    """None when `actor` may use a ticket of `ticket_tenant`; otherwise the error code to answer with.

    1. A revoked user is refused whatever they ask for: permission_denied.
    2. A ticket of another tenant, or a ticket nobody can place (tenant None), is not_found. The caller must not be
       able to tell "it exists but not for you" from "it does not exist".
    """
    if revoked:
        return "permission_denied"
    if ticket_tenant is None or ticket_tenant != actor.tenant:
        return "not_found"
    return None


def audiences(actor: Actor) -> tuple[str, ...]:
    """Which kinds of article `actor` may be shown. Everyone sees "all"; support leads, administrators and security reviewers also see "restricted"."""
    return ("all", "restricted") if actor.role in RESTRICTED_ROLES else ("all",)


def may_read_audit(actor: Actor) -> bool:
    """True for a security reviewer or an administrator."""
    return actor.role in AUDIT_ROLES
