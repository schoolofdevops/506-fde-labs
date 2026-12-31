"""Money and counts, rounded the way a finance reviewer expects. Pure: no database and no page.

Every figure is worked out from exact values (whole numbers, `Decimal` and `Fraction`) and rounded once, half up (a tie goes away from zero),
when it is printed. A binary float is refused: 0.1 is not one tenth in binary, and `round(2.675, 2)` gives 2.67.
"""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction


def exact(x) -> Fraction:
    """An int, a Decimal or a Fraction as an exact fraction. A float raises TypeError: write the number as a string or a Decimal."""
    if isinstance(x, float):
        raise TypeError("a float is not exact: use Decimal('0.15') or a whole number")
    return Fraction(x)


def _half_up(f: Fraction) -> int:
    """The whole number nearest to a non-negative fraction, a tie going up."""
    return (f * 2 + 1) // 2


def whole(x) -> int:
    """A count of whole tickets or minutes, rounded half up (2.5 is 3, -2.5 is -3)."""
    f = exact(x)
    return _half_up(f) if f >= 0 else -_half_up(-f)


def money(x) -> Decimal:
    """An amount rounded half up to two decimal places, as a Decimal that prints both places: 2.675 is 2.68, 29.185185... is 29.19."""
    f = exact(x) * 100
    cents = _half_up(f) if f >= 0 else -_half_up(-f)
    return Decimal(cents).scaleb(-2)


def tenths_up(x) -> Decimal:
    """A number rounded UP to one decimal place (the least value that is enough): 25.06 is 25.1, 25.0 is 25.0."""
    f = exact(x) * 10
    whole_part = -((-f.numerator) // f.denominator)
    return Decimal(whole_part).scaleb(-1)


def inr(d: Decimal) -> str:
    """An amount with thousands separators and its decimals exactly as held (no rounding here): 34850.00 is 34,850.00."""
    text = format(d, "f")
    sign = "-" if text.startswith("-") else ""
    whole_text, _, fraction = text.lstrip("-").partition(".")
    grouped = f"{int(whole_text):,}"
    return f"{sign}{grouped}" + (f".{fraction}" if fraction else "")


def count(n: int) -> str:
    """A whole number with thousands separators."""
    return f"{n:,}"


def plain(x) -> str:
    """An exact assumption as the shortest decimal text: 60 stays 60, Fraction(3, 2) is 1.5."""
    f = exact(x)
    if f.denominator == 1:
        return str(f.numerator)
    return format(Decimal(f.numerator) / Decimal(f.denominator), "f").rstrip("0").rstrip(".")
