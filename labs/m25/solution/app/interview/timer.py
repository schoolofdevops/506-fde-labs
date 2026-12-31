"""The clock of the timed exercise. A start and a stop, in UTC, kept in a small file. The elapsed time is shown and never judged.

A practice target is printed next to the elapsed time so you can see how you did. No check reads the elapsed time: a slow machine or a slow first read must
not fail anything. The only thing a check asks of this record is that it has a start and a stop that is not earlier than the start.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

PATH = Path("var") / "interview-timer.json"
FORMAT = "%Y-%m-%dT%H:%M:%SZ"
EXAMPLE = "2026-12-14T09:00:00Z"


class TimerError(Exception):
    """The clock cannot do what was asked (no start yet, a damaged file)."""


def stamp(now: datetime) -> str:
    return now.astimezone(timezone.utc).strftime(FORMAT)


def parse(text) -> datetime | None:
    try:
        return datetime.strptime(str(text), FORMAT).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def read(path: Path) -> dict | None:
    path = Path(path)
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise TimerError(f"{path.as_posix()} cannot be read ({e}). Start again: uv run python -m app.interview timer start")
    if not isinstance(record, dict):
        raise TimerError(f"{path.as_posix()} cannot be read (it is not a clock record). Start again: uv run python -m app.interview timer start")
    return record


def write(path: Path, record: dict) -> dict:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


def start(path: Path, now: datetime | None = None) -> dict:
    """Start the clock. A new start clears an earlier stop."""
    return write(path, {"start": stamp(now or datetime.now(timezone.utc))})


def stop(path: Path, now: datetime | None = None) -> dict:
    """Stop the clock. The first stop is kept: running it again later changes nothing."""
    record = read(path)
    if not record or "start" not in record:
        raise TimerError("start the clock first: uv run python -m app.interview timer start")
    if "stop" in record:
        return record
    return write(path, {"start": record["start"], "stop": stamp(now or datetime.now(timezone.utc))})


def elapsed(record: dict | None) -> int | None:
    """Whole seconds between start and stop, or None until there is a stop."""
    if not record or "start" not in record or "stop" not in record:
        return None
    a, b = parse(record["start"]), parse(record["stop"])
    return None if a is None or b is None else int((b - a).total_seconds())


def clock(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def verdict(seconds: int, target_minutes: int) -> str:
    target = clock(target_minutes * 60)
    where = f"within the practice target of {target}" if seconds <= target_minutes * 60 else f"over the practice target of {target} by {clock(seconds - target_minutes * 60)}"
    return f"{where}. The target is for you: it is not a condition of any check."


def problems(record: dict | None) -> list[str]:
    """What stops a record from being a clock record of a finished run. Time taken is never one of them."""
    if not record:
        return ["there is no clock record yet: run timer start"]
    a = parse(record.get("start"))
    if a is None:
        return [f"the start is not a time written as {EXAMPLE}"]
    if "stop" not in record:
        return ["the clock was started and never stopped: run timer stop"]
    b = parse(record["stop"])
    if b is None:
        return [f"the stop is not a time written as {EXAMPLE}"]
    if b < a:
        return ["the stop is earlier than the start"]
    return []
