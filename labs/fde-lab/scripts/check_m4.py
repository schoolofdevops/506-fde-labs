"""Check the module 4 work. Usage: uv run python scripts/check_m4.py

Reads deliverables/support/ (or $FDE_LAB_ROOT/deliverables/support/) and edits nothing.
It checks four things: the interview log shows the key facts were asked for, the stakeholder map names a
known person for every role, the discovery notes name the three past tickets, and no line is both
an observed fact and an assumption. It never judges how well you wrote.
Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m4-discovery or FAIL m4-discovery: ...
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fieldkit import docs, interview  # noqa: E402
from fieldkit.paths import lab_root  # noqa: E402

KEY_FACTS = {
    "real_deadline": "the real deadline",
    "no_baseline": "the missing baseline",
    "copy_time": "the time spent copying evidence",
    "sandbox_only": "sandbox and read-only access",
    "restricted": "restricted runbooks and records",
    "other_customer": "the other customer",
}
PEOPLE = ["anjali", "tomas", "kenji", "farah", "dmitri"]


def section_lines(path: Path, title: str) -> list[str]:
    secs = docs._sections(path.read_text(encoding="utf-8"))
    i = docs._find(secs, title)
    return [] if i is None else docs._content(docs._body(secs, i))


def main() -> int:
    deliver = lab_root() / "deliverables" / "support"
    log, smap, notes = deliver / "interview-log.md", deliver / "stakeholder-map.md", deliver / "discovery-notes.md"
    for p in (log, smap, notes):
        if not p.is_file():
            print(f"SKIP m4-discovery: {p.name} not found in deliverables/support/")
            return 2
    tickets = [t["id"] for t in json.loads((lab_root() / "packs" / "support" / "fixtures" / "last-three-tickets.json").read_text())["tickets"]]
    problems: list[str] = []

    def part(name: str, ok: bool, good: str, bad: str) -> None:
        print(f"{'PASS' if ok else 'FAIL'} {name:<10} {good if ok else bad}")
        if not ok:
            problems.append(name)

    seen = interview.revealed_so_far("support")
    missing = [v for k, v in KEY_FACTS.items() if k not in seen]
    part("interview", not missing, f"you asked for all {len(KEY_FACTS)} key facts", "you have not yet asked about: " + ", ".join(missing))

    roles = ["Decision maker", "Champion", "Operator", "Blocker", "Support owner"]
    named = {r: [p for p in PEOPLE if p in " ".join(section_lines(smap, r)).lower()] for r in roles}
    nobody = [r for r in roles if not named[r]]
    part("map", not nobody, "every role names a person from the interviews", "no known person named under: " + ", ".join(nobody))
    ok = "anjali" in named["Decision maker"] and "farah" in named["Blocker"]
    part("people", ok, "the decision maker and the blocker match what the interviews showed",
         "check the decision maker and the blocker against what Anjali said")

    ex = " ".join(section_lines(notes, "Three real examples"))
    absent = [t for t in tickets if t not in ex]
    part("examples", not absent, "all three tickets are named", f"three real examples must name all three tickets; missing {', '.join(absent)}")

    obs, ass = section_lines(notes, "Observed facts"), section_lines(notes, "Assumptions")
    clean = lambda s: re.sub(r"^[-*\d.\s]+", "", s).strip().lower()
    both = {clean(x) for x in obs} & {clean(x) for x in ass}
    part("sorting", len(obs) >= 3 and len(ass) >= 1 and not both,
         f"{len(obs)} observed facts and {len(ass)} assumptions, kept apart",
         "need at least 3 observed facts and 1 assumption, and no line in both" + (f" (in both: {sorted(both)[0]})" if both else ""))
    if problems:
        print("FAIL m4-discovery: fix " + ", ".join(problems))
        return 1
    print("PASS m4-discovery")
    return 0


if __name__ == "__main__":
    sys.exit(main())
