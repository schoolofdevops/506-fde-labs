"""The system design review (optional section): four rules over your four answers. Pure: text in, results out; a folder to look for the files you name.

Each answer is in your own words about the work you did. The rules ask for the length of a spoken answer, a reason, what could go wrong, and at least two answers that
point at a file of your own working folder that exists. They never judge whether the design is the right one.
"""
from __future__ import annotations

import re
from pathlib import Path

from .text import Result, has_any, sections, words

PATH = re.compile(r"[\w.-]+(?:/[\w.-]+)+")


def answers(doc: str, cfg: dict) -> list[tuple[str, str]]:
    found = sections(doc)
    return [(label, found.get(label.lower(), "")) for label in cfg["sections"]]


def names_a_file(body: str, root: Path) -> bool:
    for token in PATH.findall(body):
        if (Path(root) / token.strip(".,;:()\"'")).is_file():
            return True
    return False


def rule_answers(items, root, cfg) -> Result:
    problems = []
    for label, body in items:
        n = words(body)
        if n < cfg["min_words"]:
            problems.append(f"{label} ({n} of {cfg['min_words']} words)")
        elif n > cfg["max_words"]:
            problems.append(f"{label} ({n} words, at most {cfg['max_words']})")
    return Result("answers", not problems, "all four answers are the length of a spoken answer" if not problems else "length: " + ", ".join(problems))


def rule_reasons(items, root, cfg) -> Result:
    bare = [label for label, body in items if not has_any(body, cfg["reason_words"])]
    return Result("reasons", not bare, "every answer gives a reason" if not bare else "no reason given in: " + ", ".join(bare))


def rule_risks(items, root, cfg) -> Result:
    calm = [label for label, body in items if not has_any(body + " ", cfg["risk_words"])]
    return Result("risks", not calm, "every answer says what could go wrong" if not calm else "nothing could go wrong, says: " + ", ".join(calm))


def rule_grounded(items, root, cfg) -> Result:
    n = sum(1 for _, body in items if names_a_file(body, root))
    return Result("grounded", n >= cfg["min_grounded"], f"{n} of {cfg['min_grounded']} answers name a file of your working folder that exists")


def check(doc: str, root: Path, cfg: dict) -> list[Result]:
    items = answers(doc, cfg)
    return [rule_answers(items, root, cfg), rule_reasons(items, root, cfg), rule_risks(items, root, cfg), rule_grounded(items, root, cfg)]
