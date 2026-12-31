"""Which tenant a customer belongs to.

The ticketing sandbox is Corvane's, so a customer is Corvane's unless it is listed here. These three customers belong to the
second synthetic tenant, `tenant-b`, so the one ticketing system holds the tickets of two tenants, as a shared support platform does.
Synthetic data. A real deployment reads this from the account system and has no default.
"""
from __future__ import annotations

HOME = "corvane"
TENANT_B_CUSTOMERS = frozenset({"CUS-1711", "CUS-2582", "CUS-1663"})  # tickets TKT-44024, TKT-44025 and TKT-44030


def of(customer_id: str | None) -> str | None:
    """The tenant of a customer, or None when there is no customer (a ticket nobody can place)."""
    if not customer_id:
        return None
    return "tenant-b" if customer_id in TENANT_B_CUSTOMERS else HOME
