"""Is the twelve-hour plan complete? Five rules over the table of hours against tasks. Pure: text in, rows and results out."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .accept import sections


@dataclass(frozen=True)
class Result:
    id: str
    ok: bool
    why: str


def rows(text: str) -> list[dict]:
    """The data rows of the table under `Hours against tasks`: {hours, task, planned} with planned a whole number or None."""
    out = []
    for line in sections(text).get("hours against tasks", "").splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) != 4 or all(set(c) <= set("-: ") for c in cells) or cells[0].lower() == "hours":
            continue
        out.append({"hours": cells[0], "task": cells[2], "planned": int(cells[3]) if cells[3].isdigit() else None})
    return out


def evaluate(text: str, rules: dict) -> tuple[list[dict], list[Result]]:
    plan = rules["plan"]
    table = rows(text)
    secs = sections(text)
    results = [Result("blocks", len(table) == plan["blocks"], f"{len(table)} blocks" if len(table) == plan["blocks"] else
                      f"{len(table)} blocks in the table; the twelve hours have {plan['blocks']}")]
    thin = [r["hours"] for r in table if len(r["task"].split()) < plan["min_task_words"]]
    results.append(Result("tasks", bool(table) and not thin, "every block has a task" if table and not thin else
                          "the task is missing or too short for the block of hours " + (", ".join(thin) if thin else "(no rows)")))
    if any(r["planned"] is None for r in table) or not table:
        results.append(Result("hours", False, "a Planned cell is not a whole number"))
    else:
        total = sum(r["planned"] for r in table)
        results.append(Result("hours", total == plan["hours"], f"the hours add up to {plan['hours']}" if total == plan["hours"] else
                              f"the hours add up to {total}, not {plan['hours']}"))
    reused = secs.get("reused component", "").lower()
    hit = next((c for c in plan["components"] if c in reused), None)
    results.append(Result("reuse", hit is not None, f"names a component the engagement has ({hit})" if hit else
                          "name one component of the Corvane engagement: " + ", ".join(plan["components"])))
    limit = secs.get("where reuse stops", "")
    results.append(Result("limit", len(re.findall(r"\w+", limit)) >= 5, "says where reuse stops" if len(re.findall(r"\w+", limit)) >= 5 else
                          "write a sentence: what the component does not carry for this customer"))
    return table, results
