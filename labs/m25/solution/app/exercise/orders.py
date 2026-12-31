"""Reads the purchase-order answer of the practice ERP into `Order` records. Pure: one answer in, records out.

This is the file of the timed exercise. The tests in app/tests/test_exercise_orders.py read an answer the ERP sent after an update, and not all of them pass.
Find out why with the real answer in front of you (uv run python -m app.exercise answer), write a test of your own first, then fix this file.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Order:
    po_id: str
    item_id: str
    supplier: str
    status: str
    qty: int
    promised_date: str
    expedited: bool


def read_flag(value) -> bool:
    """The ERP's `expedited` field: true or false (version 1), or the text "Y" or "N" (version 2). Anything else is refused, not guessed."""
    if value is True or value is False:
        return value
    if value == "Y":
        return True
    if value == "N":
        return False
    raise ValueError(f"expedited should be true, false, 'Y' or 'N', not {value!r}")


def read_order(record: dict) -> Order:
    return Order(po_id=record["po_id"], item_id=record["item_id"], supplier=record["supplier"], status=record["status"],
                 qty=int(record["qty"]), promised_date=record["promised_date"], expedited=read_flag(record["expedited"]))


def read_orders(answer: dict) -> list[Order]:
    """Every order of the answer once, in the order each first appeared: a later record of the same order replaces an earlier one."""
    latest: dict[str, Order] = {}
    for record in answer["orders"]:
        order = read_order(record)
        latest[order.po_id] = order
    return list(latest.values())


def expedited_orders(orders: list[Order]) -> list[str]:
    """The ids of the expedited orders, sorted."""
    return sorted(o.po_id for o in orders if o.expedited)
