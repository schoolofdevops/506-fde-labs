"""What of the connector is shared code, what is profile, and what could not be generalised, and why. Plain text from two profiles."""
from __future__ import annotations

from pathlib import Path

from ..metrics.report import table
from .profile import NAMES, SETTINGS, Profile, shown, to_dict

SCHEMA_FILE = Path(__file__).resolve().parent.parent / "connector" / "schema.sql"

SHARED = (
    ("walk the pages by cursor", "connector/source.py read_all", "the cursor ends the walk, whatever it is called"),
    ("retry a 429 or a 503", "connector/source.py _get", "waits come from the profile"),
    ("map a record through a profile", "reuse/mapping.py map_record", "the profile names the fields"),
    ("count a repeat once, hold a conflict", "reuse/reader.py run", "needs the id, the time, the compared fields"),
    ("make the numbers add up", "reuse/reader.py run", "sent = mapped + repeats + held, any source"),
    ("write every time in UTC", "reuse/mapping.py parse_time", "two formats, named in the profile"),
)


def plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n} {word if n == 1 else (many or word + 's')}"


def cell(value) -> str:
    if isinstance(value, (list, tuple)):
        return plural(len(value), "name")
    text = shown(value)
    return text if len(text) <= 24 else text[:21] + "..."


def differing(a: Profile, b: Profile) -> int:
    da, db = to_dict(a), to_dict(b)
    return sum(1 for group, setting, _ in SETTINGS if da[group][setting] != db[group][setting])


def not_generalised(a: Profile, b: Profile) -> list[list[str]]:
    schema = SCHEMA_FILE.read_text(encoding="utf-8") if SCHEMA_FILE.is_file() else ""
    rows = []
    for p in (a, b):
        if not p.since_param:
            rows.append(["read only what changed", "platform gap", f"{p.name} has no time filter: every run reads all"])
    rows.append(["write a note back", "platform gap", "the carrier API has no notes route"])
    pinned = "TKT-" in schema and "customer_id" in schema
    rows.append(["store the records", "customer-specific", "the table pins TKT-NNNNN and needs a customer"
                 if pinned else "the table needs a decision for every new source"])
    rows.append(["the evidence panel", "customer-specific", "built on Corvane's plans and articles"])
    rows.append(["check for changed fields", "reusable, not yet", "schema_drift still reads Corvane's field list"])
    return rows


def render(a: Profile, b: Profile) -> str:
    n_differ = differing(a, b)
    lines = ["Shared code: the same for every source", table(["shared code", "where", "why it can be shared"], [list(r) for r in SHARED]), ""]
    da, db = to_dict(a), to_dict(b)
    prof = []
    for group, setting, _ in SETTINGS:
        x, y = da[group][setting], db[group][setting]
        prof.append([setting, cell(x), cell(y), "differs" if x != y else "same"])
    lines += [f"Profile: what differs from one source to the next ({len(NAMES)} settings)", table(["setting", a.name, b.name, "same or differs"], prof), ""]
    gaps = not_generalised(a, b)
    lines += ["Not generalised: what the profile cannot carry, and why", table(["item", "kind", "why"], gaps), ""]
    n_gap = sum(r[1] == "platform gap" for r in gaps)
    n_cust = sum(r[1] == "customer-specific" for r in gaps)
    n_next = sum(r[1].startswith("reusable") for r in gaps)
    lines.append(f"sorted: {plural(len(SHARED), 'piece')} of shared code, {len(NAMES)} profile settings ({n_differ} differ),")
    lines.append(f"  {plural(n_gap, 'platform gap')}, {plural(n_cust, 'customer-specific item')}, {n_next} reusable but not moved yet")
    return "\n".join(lines) + "\n"
