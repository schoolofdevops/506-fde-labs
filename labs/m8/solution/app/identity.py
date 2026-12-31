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
    "anjali": ("corvane", "support_lead", "user"),
    "kenji": ("corvane", "admin", "user"),
    "farah": ("corvane", "security_reviewer", "user"),
    "tester-b": ("tenant-b", "analyst", "user"),
    "revoked-user": ("corvane", "analyst", "user"),
    "svc-sync": ("corvane", "analyst", "workload"),
}
DEFAULT_USER = "tomas"


@dataclass(frozen=True)
class Actor:
    user: str
    tenant: str
    role: str
    kind: str  # "user" or "workload"


def current_actor(request: Request) -> Actor:
    user = request.headers.get("X-Lab-User", DEFAULT_USER)
    if user not in PRINCIPALS:
        raise AppError(403, "permission_denied", f"{user} is not a known user")
    tenant, role, kind = PRINCIPALS[user]
    actor = Actor(user=user, tenant=request.headers.get("X-Lab-Tenant", tenant), role=role, kind=kind)
    request.state.actor = actor
    return actor
