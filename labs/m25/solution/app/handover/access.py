"""Taking a person's access away and giving it back, for the customer's administrator. The list is the table app.revocations of module 14.

The page reads that table on every request, so a revocation takes effect on the next request and needs no deployment. Both functions
refuse a caller whose role is not one that may do this (an administrator or a security reviewer), and both write an audit record.
"""
from __future__ import annotations

import psycopg

from ..actions import audit
from ..identity import PRINCIPALS, actor_named

ALLOWED_ROLES = ("admin", "security_reviewer")


class Refused(Exception):
    """Carries one sentence for a person."""


def _caller(by: str, user: str):
    if by not in PRINCIPALS:
        raise Refused(f"{by} is not a known user")
    if user not in PRINCIPALS:
        raise Refused(f"{user} is not a known user")
    actor = actor_named(by)
    if actor.role not in ALLOWED_ROLES:
        raise Refused(f"{by} is a {actor.role}: only an administrator or a security reviewer can change who has access")
    if by == user:
        raise Refused("nobody changes their own access: ask the other person who may")
    return actor


def revoke(conn: psycopg.Connection, user: str, by: str, reason: str) -> None:
    actor = _caller(by, user)
    conn.execute("""INSERT INTO revocations (user_name, revoked_by, reason) VALUES (%s, %s, %s)
                    ON CONFLICT (user_name) DO UPDATE SET revoked_by = EXCLUDED.revoked_by, reason = EXCLUDED.reason, revoked_at = now()""",
                 (user, by, reason))
    conn.commit()
    audit.record(conn, actor, "revoke_access", user, "allowed", reason[:200])


def restore(conn: psycopg.Connection, user: str, by: str) -> bool:
    """True when the user had been revoked."""
    actor = _caller(by, user)
    n = conn.execute("DELETE FROM revocations WHERE user_name = %s", (user,)).rowcount
    conn.commit()
    audit.record(conn, actor, "restore_access", user, "allowed")
    return n > 0
