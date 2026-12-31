"""Two ways to decide which lookups to run for one ticket.

fixed    every lookup, in the same order, for every ticket. No model is asked. This is what the page does.
chosen   a model is shown the ticket and the tools and asked, one step at a time, which lookup to run next
         (task choose_lookup). The model only names a tool; this code runs it, through tools.call().

The loop that lets a model choose is bounded here, not by the model: at most MAX_STEPS lookups, never the same
lookup twice, and a refused request ends it. Whatever happens, the caller gets a Path that says how it ended.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from ..ai.adapter import ModelResult
from . import tools

MAX_STEPS = 4


@dataclass
class Step:
    tool: str
    arguments: dict
    found: list[str] = field(default_factory=list)   # the ids of the evidence items the lookup returned
    refused: str = ""                                # why the request was not run


@dataclass
class Path:
    name: str                                        # fixed or chosen
    steps: list[Step] = field(default_factory=list)
    items: list[dict] = field(default_factory=list)
    calls: list[ModelResult] = field(default_factory=list)
    ended: str = ""                                  # how the run ended, in words

    @property
    def lookups(self) -> int:
        return sum(1 for s in self.steps if not s.refused)

    @property
    def cost_units(self) -> int:
        return sum(c.cost_units for c in self.calls)

    @property
    def refused(self) -> bool:
        return any(s.refused for s in self.steps)


def fixed(conn, ticket: dict, now: str, audiences: tuple[str, ...] = ("all",)) -> Path:
    path = Path("fixed", ended="every lookup was run")
    for name in tools.LOOKUPS:
        args = {"ticket_id": ticket["ticket_id"]}
        found = tools.call(conn, name, args, ticket["ticket_id"], now, audiences)
        path.steps.append(Step(name, args, [i["id"] for i in found]))
        path.items += found
    return path


def choose_payload(ticket: dict, seen: list[dict]) -> dict:
    """What the model is shown at each step. Only fields that are the same on every run (no fetch time, no status)."""
    return {"ticket": {"id": ticket["ticket_id"], "subject": ticket["subject"], "category": ticket["category"]},
            "tools": tools.described(tools.LOOKUPS), "seen": seen}


def _summary(item: dict) -> dict:
    return {k: item[k] for k in ("id", "ref", "title", "authority", "effective_date")}


def parse_choice(text: str) -> tuple[str, dict]:
    """The model's answer as (tool name, arguments). ("done", {}) means it wants no more lookups. Raises ValueError."""
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("tool"), str):
        raise ValueError("the answer has no tool name")
    return data["tool"], data.get("arguments") or {}


def chosen(conn, ticket: dict, model, now: str, correlation_id: str = "", audiences: tuple[str, ...] = ("all",)) -> Path:
    path, seen = Path("chosen"), []
    for _ in range(MAX_STEPS):
        answer = model.complete("choose_lookup", choose_payload(ticket, list(seen)), correlation_id)
        path.calls.append(answer)
        if answer.source == "fallback":
            path.ended = f"no model answer ({answer.reason})"
            return path
        try:
            name, args = parse_choice(answer.output)
        except ValueError as e:
            path.ended = f"the model's answer could not be read ({e})"
            return path
        if name == "done":
            path.ended = "the model said it had enough"
            return path
        if any(s.tool == name and s.arguments == args for s in path.steps):
            path.ended = f"the model asked for {name} a second time"
            return path
        try:
            found = tools.call(conn, name, args, ticket["ticket_id"], now, audiences)
        except tools.ToolRefused as e:
            path.steps.append(Step(name, args, refused=str(e)))
            path.ended = "a request was refused"
            return path
        path.steps.append(Step(name, args, [i["id"] for i in found]))
        path.items += found
        seen.append({"tool": name, "arguments": args, "found": [_summary(i) for i in found]})
    path.ended = f"the limit of {MAX_STEPS} lookups was reached"
    return path


def _same(item: dict) -> tuple:
    return item["source"], item["ref"], item["version"]


def missed(fixed_path: Path, chosen_path: Path) -> list[dict]:
    """Evidence the fixed workflow found for this ticket and the chosen path did not."""
    have = {_same(i) for i in chosen_path.items}
    return [i for i in fixed_path.items if _same(i) not in have]


def foreign(fixed_path: Path, chosen_path: Path) -> list[dict]:
    """Evidence on the chosen path that the fixed workflow would never show for this ticket."""
    allowed = {_same(i) for i in fixed_path.items}
    return [i for i in chosen_path.items if _same(i) not in allowed]
