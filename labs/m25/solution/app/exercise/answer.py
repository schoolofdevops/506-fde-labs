"""The purchase-order answer of the practice ERP, in two versions. Pure: built from the seeded records, no service, no network.

Version 1 is what the reader was written for: the field `expedited` is true or false. Version 2 is what the ERP sends after its update: the same records,
the same fields, and one difference, `expedited` is the text "Y" or "N". The data is made for the lab (module 23); nothing here is a real supplier's.
"""
from __future__ import annotations

from mocks.erp import seed


def old_answer() -> dict:
    """Version 1: `expedited` is true or false."""
    return {"api_version": 1, "as_of": seed.AS_OF, "orders": [dict(p) for p in seed.purchase_orders()]}


def changed_answer() -> dict:
    """Version 2: every record as in version 1, with `expedited` written as the text "Y" or "N"."""
    orders = []
    for p in seed.purchase_orders():
        record = dict(p)
        record["expedited"] = "Y" if p["expedited"] else "N"
        orders.append(record)
    return {"api_version": 2, "as_of": seed.AS_OF, "orders": orders}
