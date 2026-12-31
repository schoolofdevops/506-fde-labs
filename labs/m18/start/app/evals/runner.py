"""Run one system over a list of cases, and the regression set that guards the failures already found."""
from __future__ import annotations

from ..evidence import items
from . import systems
from .cases import Case, CaseError, append, newest, load, next_id
from .grade import grade
from .report import Scored
from pathlib import Path


def evaluate(conn, model, cases: list[Case], system: str) -> list[Scored]:
    """Run `system` (baseline or candidate) on every case and grade each outcome. The same ticket and evidence give the
    same payload, so a recorded model answers the same way every time."""
    run = {"baseline": systems.baseline, "candidate": systems.candidate}[system]
    out = []
    for case in cases:
        found = items.gather(conn, case.ticket_id, systems.FETCHED)
        if found.ticket is None:
            raise CaseError(f"{case.case_id}: {case.ticket_id} is not in the synced store yet")
        if found.ticket["category"] != case.category:
            raise CaseError(f"{case.case_id}: {case.ticket_id} is in category {found.ticket['category']}, the case says {case.category}")
        outcome = run(found.ticket, found.items, model)
        out.append(Scored(case, outcome, grade(case, outcome)))
    return out


def promote(dev: list[Case], existing: list[Case], case_ids: list[str], why: str) -> list[Case]:
    """Copy failed cases into the regression set. Each copy keeps the labels, gets the regression set's own id, and
    records where it came from and why. A case that is already there is skipped."""
    by_id = {c.case_id: c for c in dev}
    unknown = [i for i in case_ids if i not in by_id]
    if unknown:
        raise CaseError("there is no case " + ", ".join(unknown) + " in the dev set")
    have = {c.from_case for c in existing}
    made, pool = [], list(existing)
    for case_id in case_ids:
        if case_id in have:
            continue
        src = by_id[case_id]
        new = Case(next_id(pool), src.category, src.stratum, src.ticket_id, src.expected_evidence, src.permitted_actions,
                   src.expected_decision, from_case=src.case_id, why=why)
        pool.append(new)
        made.append(new)
    return made


def regression_path(root: Path) -> Path:
    try:
        return newest("regression", root)
    except CaseError:
        return root / "regression" / "v1" / "cases.jsonl"


def save(path: Path, cases: list[Case]) -> None:
    for c in cases:
        append(path, c)


def load_if_there(path: Path) -> list[Case]:
    return load(path) if path.is_file() else []
