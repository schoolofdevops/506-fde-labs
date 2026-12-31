"""What /health says when it is asked about the data as well as the process (HEALTH_CHECKS_DATA=on)."""
from __future__ import annotations

from ..observe.rules import STALE_AFTER_MINUTES


def verdict(oldest_copy_minutes: int | None, limit_minutes: int = STALE_AFTER_MINUTES) -> str:
    """"ok" or "degraded". Degraded when the oldest saved copy is older than the limit, or when there is no copy to measure. Exactly at the limit is ok."""
    return "degraded" if oldest_copy_minutes is None or oldest_copy_minutes > limit_minutes else "ok"
