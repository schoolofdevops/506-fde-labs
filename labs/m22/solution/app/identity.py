"""Who is calling. The only place the two lab headers are read.

Identity is synthetic in this course: the caller sends X-Lab-User and X-Lab-Tenant and the app trusts them as given.
There is no sign-in. Anyone who can reach the port can claim to be anyone.
"""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from .errors import AppError

# user: (tenant, role, kind)
PRINCIPALS = {
    "tomas": ("corvane", "analyst", "user"),
    "meera": ("corvane", "analyst", "user"),   # module 18: the two other analysts of the recorded observation
    "joel": ("corvane", "analyst", "user"),
    "anjali": ("corvane", "support_lead", "user"),
    "kenji": ("corvane", "admin", "user"),
    "farah": ("corvane", "security_reviewer", "user"),
    "tester-b": ("tenant-b", "analyst", "user"),
    "revoked-user": ("corvane", "analyst", "user"),
    "svc-sync": ("corvane", "analyst", "workload"),
}
DEFAULT_USER = "tomas"
USER_HEADER, TENANT_HEADER = "X-Lab-User", "X-Lab-Tenant"  # module 14: the probe sends these names too


@dataclass(frozen=True)
class Actor:
    user: str
    tenant: str
    role: str
    kind: str  # "user" or "workload"


def actor_named(user: str, tenant: str | None = None) -> Actor:
    """The actor for a user name. Used where there is no web request: the command line and the MCP server (module 11)."""
    if user not in PRINCIPALS:
        raise AppError(403, "permission_denied", f"{user} is not a known user")
    home, role, kind = PRINCIPALS[user]
    return Actor(user=user, tenant=tenant or home, role=role, kind=kind)


def current_actor(request: Request) -> Actor:
    actor = actor_named(request.headers.get(USER_HEADER, DEFAULT_USER), request.headers.get(TENANT_HEADER))
    request.state.actor = actor
    return actor
