"""The cost of one successful task. A pure function: no database and no page, so a test can run with nothing started.

A cost divided by a handful of tasks is a number that looks like a measurement and is not: three successful tasks make a cost per task that
one more task would change by a third. So the business case divides only when there are enough successful tasks to divide by, and says
why when there are not. The limit is the one module 19 uses for a rate (MIN_CASES, 10). It is this lab's own rule, not a published one.
"""
from __future__ import annotations

from decimal import Decimal

from ..metrics.rates import MIN_CASES
from .money import money

MIN_ACCEPTED = MIN_CASES   # fewer successful tasks than this are too few to divide a cost by


def cost_per_accepted(total_cost: Decimal, accepted: int) -> Decimal:
    """The cost of one successful task, in the same money as `total_cost`, rounded half up to two decimal places.

    1. A negative cost cannot be: raise ValueError.
    2. Fewer than MIN_ACCEPTED successful tasks (none, or a negative count, included): raise ValueError whose message names the count and the
       limit, for example "9 successful tasks is under 10: too few to divide a cost by".
    3. Otherwise the cost divided by the count, rounded with the supplied `money`, for example 39400 over 1350 is 29.19.
    """
    if total_cost < 0:
        raise ValueError(f"a cost of {total_cost} cannot be negative")
    if accepted < MIN_ACCEPTED:
        raise ValueError(f"{accepted} successful tasks is under {MIN_ACCEPTED}: too few to divide a cost by")
    return money(total_cost / accepted)
