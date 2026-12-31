"""The ownership table (deliverables/support/ownership.toml). Pure: text in, rows and sentences out.

Every alert, every switch and every recurring job has a Corvane owner, a Corvane backup and a way to reach them. A thing the
application has and the table lacks is a problem, and so is an owner or a backup who works for the vendor.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass

from ..observe.rules import DECISIONS
from . import perms

SWITCHES = ("GENERATION_ENABLED", "EXTERNAL_MODEL_CALLS")   # app/ai/switches.py NAMES (a test compares them)
FIXED_THINGS = ("scheduled ticket sync", "access revocation list", "release stage", "monthly cost review", "runbook")
HEADER = ("thing", "kind", "owner", "backup", "reached")


@dataclass(frozen=True)
class Row:
    name: str
    kind: str
    owner: str
    backup: str
    reached: str


def required() -> list[str]:
    """The things the table must have a row for: one per alert the application sends, one per switch, and the recurring jobs."""
    return [f"{a} alert" for a in DECISIONS] + [f"{s} switch" for s in SWITCHES] + list(FIXED_THINGS)


def parse(text: str) -> list[Row]:
    """The rows of the file. Raises ValueError with one sentence when the file cannot be read."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ValueError(f"the ownership file cannot be read: {e}") from e
    rows = []
    for n, t in enumerate(data.get("thing", []), start=1):
        rows.append(Row(*(str(t.get(k, "")).strip() for k in ("name", "kind", "owner", "backup", "reached"))))
        if not rows[-1].name:
            raise ValueError(f"row {n} of the ownership file has no name")
    return rows


def _person(who: str, label: str, name: str) -> str | None:
    w = who.strip().lower()
    if not w:
        return f"{name}: no {label}"
    if w in perms.VENDOR_PEOPLE:
        return f"{name}: the {label}, {w}, works for Quillstone; name a Corvane person"
    if w not in perms.CUSTOMER_PEOPLE:
        return f"{name}: the {label}, {w}, is not a known Corvane person"
    return None


def problems(rows: list[Row]) -> list[str]:
    """One sentence for each thing wrong with the table, in the order of the rows; the things with no row come last."""
    out: list[str] = []
    seen: dict[str, int] = {}
    for r in rows:
        key = r.name.lower()
        seen[key] = seen.get(key, 0) + 1
        for who, label in ((r.owner, "owner"), (r.backup, "backup")):
            p = _person(who, label, r.name)
            if p:
                out.append(p)
        if r.owner and r.owner.lower() == r.backup.lower():
            out.append(f"{r.name}: the owner and the backup are the same person")
        if not r.reached:
            out.append(f"{r.name}: nothing says how to reach {r.owner or 'the owner'}")
        name = r.name.lower()
        if name.endswith(" alert") and name.removesuffix(" alert") in DECISIONS:
            want = DECISIONS[name.removesuffix(" alert")]["owner"]
            if r.owner.lower() != want and r.owner.lower() in perms.CUSTOMER_PEOPLE:
                out.append(f"{r.name}: the alert message names {want} as owner and the table says {r.owner}")
    out += [f"{name}: this name is on two rows" for name, n in seen.items() if n > 1]
    out += [f"{name}: the application has it and the table has no row for it" for name in required() if name.lower() not in seen]
    return out


def render(rows: list[Row]) -> str:
    """The table with a header row and the columns lined up; no trailing spaces."""
    cells = [HEADER] + [(r.name, r.kind, r.owner, r.backup, r.reached) for r in rows]
    widths = [max(len(c[i]) for c in cells) for i in range(len(HEADER) - 1)]
    lines = ["  ".join(c[i].ljust(widths[i]) for i in range(len(widths))) + "  " + c[-1] for c in cells]
    return "\n".join(lines)
