"""The discovery role-play (optional section): five rules over your interview log and your readback. Pure: text in, results out.

You ask the buyer's card questions with `fde ask`; the log it writes keeps every question, every answer and the ids of the facts each answer revealed. The rules count
what you asked and found, read your readback, and refuse a figure in it that no answer of the interview gave.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .text import Result, sections, whole_numbers, words

MARKER = Path("var") / "roleplay.json"
BLOCK = re.compile(r"^## (\S+) (\S+)\n\n\*\*Q:\*\* (.*?)\n\n\*\*A \(([^)]*)\):\*\* (.*?)\n\n<!-- facts:([^>]*?)-->", re.M | re.S)


@dataclass(frozen=True)
class Entry:
    person: str
    question: str
    answer: str
    facts: list[str]


def entries(log: str) -> list[Entry]:
    """Every question of an interview log written by `fde ask`, in the order asked."""
    out = []
    for _ts, person, question, _name, answer, facts in BLOCK.findall(log):
        out.append(Entry(person, question.strip(), answer.strip(), [f.strip() for f in facts.split(",") if f.strip()]))
    return out


def mark(path: Path, count: int) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"entries_before": count}) + "\n", encoding="utf-8")


def since(path: Path, found: list[Entry]) -> list[Entry]:
    """The entries asked after `roleplay start` (all of them when the role-play was never started)."""
    try:
        before = int(json.loads(Path(path).read_text(encoding="utf-8"))["entries_before"])
    except (OSError, ValueError, KeyError, TypeError):
        return found
    return found[before:]


def normal(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def rule_questions(mine: list[Entry], cfg: dict) -> Result:
    n = len({normal(e.question) for e in mine if e.person == cfg["person"]})
    return Result("questions", n >= cfg["min_questions"], f"{n} of {cfg['min_questions']} different questions asked of the buyer")


def rule_found(mine: list[Entry], cfg: dict) -> Result:
    ids = sorted({f for e in mine if e.person == cfg["person"] for f in e.facts})
    problems = []
    if len(ids) < cfg["min_facts"]:
        problems.append(f"{len(ids)} of {cfg['min_facts']} facts found")
    missing = [f for f in cfg["required_facts"] if f not in ids]
    if missing:
        problems.append("not found yet: " + ", ".join(missing))
    return Result("found", not problems, f"{len(ids)} facts found, among them the decision that hurts" if not problems else "; ".join(problems))


def rule_readback(readback: str, cfg: dict) -> Result:
    found = sections(readback)
    short = []
    for label, least in cfg["sections"]:
        n = words(found.get(label.lower(), ""))
        if n < least:
            short.append(f"{label} ({n} of {least} words)")
    return Result("readback", not short, "all three parts of the readback have text" if not short else "too little under: " + ", ".join(short))


def rule_grounded(mine: list[Entry], readback: str) -> Result:
    given = set(whole_numbers(" ".join(e.answer for e in mine)))
    body = " ".join(sections(readback).values())
    stray = sorted({n for n in whole_numbers(body) if n not in given})
    return Result("grounded", not stray, "every figure in the readback came from an answer" if not stray else "a figure no answer of this interview gave: " + ", ".join(str(n) for n in stray))


def rule_open(readback: str, cfg: dict) -> Result:
    body = sections(readback).get(cfg["sections"][2][0].lower(), "")
    return Result("open", "?" in body, "it asks what is still unknown" if "?" in body else "What I do not know yet holds no question")


def check(mine: list[Entry], readback: str, cfg: dict) -> list[Result]:
    return [rule_questions(mine, cfg), rule_found(mine, cfg), rule_readback(readback, cfg), rule_grounded(mine, readback), rule_open(readback, cfg)]
