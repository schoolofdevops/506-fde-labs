"""The self-assessment against the scoring checklist: points for each competency, never above its maximum, each with its evidence, and four
questions that need correction when the answer is yes. Pure: text and the scoring data in, a result out."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .accept import sections


@dataclass
class Result:
    rows: list[dict] = field(default_factory=list)
    total: int = 0
    maximum: int = 0
    problems: list[str] = field(default_factory=list)
    met: bool = False


def evaluate(text: str, scoring: dict) -> Result:
    secs = sections(text)
    given: dict[str, tuple[str, str]] = {}
    for line in secs.get("scores", "").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []
        if len(cells) == 3 and not all(set(c) <= set("-: ") for c in cells):
            given[re.sub(r"\s*\(\d+\)\s*$", "", cells[0]).lower()] = (cells[1], cells[2])
    r = Result(maximum=sum(c["points"] for c in scoring["competencies"]))
    for c in scoring["competencies"]:
        points_text, evidence = given.get(c["name"].lower(), (None, ""))
        row = {"name": c["name"], "max": c["points"], "points": 0, "evidence": evidence}
        if points_text is None:
            r.problems.append(f"{c['name']}: there is no row for it")
        elif not points_text.isdigit():
            r.problems.append(f"{c['name']}: write the points as a whole number (0 if none)")
        elif int(points_text) > c["points"]:
            r.problems.append(f"{c['name']}: {points_text} is above the maximum of {c['points']}")
        elif int(points_text) > 0 and not evidence:
            r.problems.append(f"{c['name']}: points need evidence from your own files")
        else:
            row["points"] = int(points_text)
        r.rows.append(row)
    answers = {m.group(1).strip().lower(): m.group(2).strip().lower()
               for m in re.finditer(r"^\s*([^:\n|]+):\s*(\S*)\s*$", secs.get("corrections check", ""), re.M)}
    for question in scoring["corrections"]:
        answer = answers.get(question.lower(), "")
        if answer not in ("yes", "no"):
            r.problems.append(f"{question}: answer yes or no")
        elif answer == "yes":
            r.problems.append(f"{question}: yes, so the work needs correction and reassessment")
    r.total = sum(row["points"] for row in r.rows)
    r.met = not r.problems and r.total >= scoring["pass_mark"]
    return r
