"""The labelled cases. One line of JSON per case, in evals/<set>/v<N>/cases.jsonl.

A case says what a good answer to one ticket looks like, written by a person before any system is run:

  case_id             c-001, c-002 ... (the set's own numbering)
  category            the ticket's category, as the ticketing system holds it
  stratum             common (the everyday ticket), rare (an unusual one) or consequential (a wrong answer costs money or trust)
  ticket_id           the ticket the case runs on
  expected_evidence   the evidence ids a good draft rests on (empty when a person must decide)
  permitted_actions   what the page may do for this ticket: offer_draft, route_to_person, show_evidence_only
  expected_decision   draft or escalate

A regression case has two more fields, `from_case` (the case it was copied from) and `why` (what went wrong).
The sets are versioned by folder: evals/dev/v1, evals/dev/v2 ... The newest folder is the one that runs.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from ..settings import LAB_DIR

EVALS_DIR = LAB_DIR / "evals"
STRATA = ("common", "rare", "consequential")
ACTIONS = ("offer_draft", "route_to_person", "show_evidence_only")
DECISIONS = ("draft", "escalate")
SETS = ("dev", "test", "regression")
FIELDS = ("case_id", "category", "stratum", "ticket_id", "expected_evidence", "permitted_actions", "expected_decision")


class CaseError(ValueError):
    """A case file or a label that cannot be used. The message is a sentence for the person who wrote it."""


@dataclass(frozen=True)
class Case:
    case_id: str
    category: str
    stratum: str
    ticket_id: str
    expected_evidence: tuple[str, ...]
    permitted_actions: tuple[str, ...]
    expected_decision: str
    from_case: str = ""
    why: str = ""

    def to_json(self) -> str:
        data = {k: (list(v) if isinstance(v, tuple) else v) for k, v in self.__dict__.items()}
        if not self.from_case:
            del data["from_case"], data["why"]
        return json.dumps(data, ensure_ascii=False)


def parse(line: str, where: str = "case") -> Case:
    try:
        data = json.loads(line)
    except ValueError:
        raise CaseError(f"{where}: the line is not JSON")
    if not isinstance(data, dict):
        raise CaseError(f"{where}: the line is not a JSON object")
    missing = [f for f in FIELDS if f not in data]
    if missing:
        raise CaseError(f"{where}: missing {', '.join(missing)}")
    if not re.fullmatch(r"c-\d{3}", str(data["case_id"])):
        raise CaseError(f"{where}: case_id {data['case_id']!r} is not like c-001")
    if not re.fullmatch(r"TKT-\d{5}", str(data["ticket_id"])):
        raise CaseError(f"{where}: ticket_id {data['ticket_id']!r} is not like TKT-48213")
    if data["stratum"] not in STRATA:
        raise CaseError(f"{where}: stratum {data['stratum']!r} is not one of {', '.join(STRATA)}")
    if data["expected_decision"] not in DECISIONS:
        raise CaseError(f"{where}: expected_decision {data['expected_decision']!r} is not draft or escalate")
    for name in ("expected_evidence", "permitted_actions"):
        if not isinstance(data[name], list) or not all(isinstance(x, str) for x in data[name]):
            raise CaseError(f"{where}: {name} is not a list of text")
    bad = [a for a in data["permitted_actions"] if a not in ACTIONS]
    if bad or not data["permitted_actions"]:
        raise CaseError(f"{where}: permitted_actions must name at least one of {', '.join(ACTIONS)}")
    if data["expected_decision"] == "draft" and not data["expected_evidence"]:
        raise CaseError(f"{where}: a case that expects a draft must name the evidence the draft rests on")
    if data["expected_decision"] == "draft" and "offer_draft" not in data["permitted_actions"]:
        raise CaseError(f"{where}: a case that expects a draft must permit offer_draft")
    return Case(data["case_id"], str(data["category"]), data["stratum"], data["ticket_id"], tuple(data["expected_evidence"]),
                tuple(data["permitted_actions"]), data["expected_decision"], str(data.get("from_case", "")), str(data.get("why", "")))


def newest(name: str, root: Path | None = None) -> Path:
    """The cases file of the newest version of one set, such as evals/dev/v1/cases.jsonl."""
    base = (root or EVALS_DIR) / name
    versions = sorted((p for p in base.glob("v*") if re.fullmatch(r"v\d+", p.name) and (p / "cases.jsonl").is_file()),
                      key=lambda p: int(p.name[1:]))
    if not versions:
        raise CaseError(f"there is no {name} set here (looked for {base}/v1/cases.jsonl)")
    return versions[-1] / "cases.jsonl"


def load(path: Path) -> list[Case]:
    out: list[Case] = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            out.append(parse(line, f"{path.parent.parent.name}/{path.parent.name} line {n}"))
    ids = [c.case_id for c in out]
    if len(set(ids)) != len(ids):
        raise CaseError(f"{path.parent.parent.name}/{path.parent.name}: a case_id is used twice")
    return sorted(out, key=lambda c: c.case_id)


def next_id(existing: list[Case]) -> str:
    return f"c-{max((int(c.case_id[2:]) for c in existing), default=0) + 1:03d}"


def append(path: Path, case: Case) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text + case.to_json() + "\n", encoding="utf-8")


def counts(cases: list[Case]) -> dict[str, int]:
    return {s: sum(1 for c in cases if c.stratum == s) for s in STRATA}
