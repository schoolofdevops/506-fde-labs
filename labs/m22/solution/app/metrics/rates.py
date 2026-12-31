"""How a rate is written down. A pure function: no database and no page, so a test can run with nothing started.

A rate is two counts before it is a percentage. "3 of 9" says how many cases it is made of; "33.3%" hides that. So every rate in the
reports is printed by `describe`, which always shows both counts and refuses to print a percentage when there are fewer than
MIN_CASES cases to take it from. The limit of 10 is this lab's own rule (it is not a published standard): it is set so that the 9
eligible cases of module 18 are under it, and most of the practice weeks are not.
"""
from __future__ import annotations

MIN_CASES = 10   # fewer cases than this get their two counts and no percentage


def percent(numerator: int, denominator: int) -> str:
    """The share as a percentage with one decimal, rounded half up, using whole numbers only: 1 of 16 is 6.25 and prints 6.3%.

    Raises ZeroDivisionError when the denominator is 0. Decimal arithmetic on a float would print 6.2% here.
    """
    tenths = (numerator * 2000 + denominator) // (2 * denominator)
    return f"{tenths // 10}.{tenths % 10}%"


def describe(numerator: int, denominator: int) -> str:
    """A rate with its counts, as one piece of text.

    1. A count that cannot be: a negative one, or a numerator over the denominator. Raise ValueError.
    2. No cases at all (denominator 0): "0 of 0 (no cases)".
    3. Fewer than MIN_CASES cases: the two counts and the reason there is no percentage, for example
       "3 of 9 (under 10 cases: no percentage)".
    4. Otherwise the two counts and the percentage, for example "62 of 140 (44.3%)".
    """
    if numerator < 0 or numerator > denominator:
        raise ValueError(f"{numerator} of {denominator} is not a count out of a total")
    if denominator == 0:
        return "0 of 0 (no cases)"
    if denominator < MIN_CASES:
        return f"{numerator} of {denominator} (under {MIN_CASES} cases: no percentage)"
    return f"{numerator} of {denominator} ({percent(numerator, denominator)})"
