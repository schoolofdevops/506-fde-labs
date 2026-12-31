"""The five rules for your 30/60/90-day plan. Pure: text in, results out.

Each of the three periods has one outcome with a number in it and one owner. The rules ask for what the course objective names, in plain words: shadowing and a
first fix, a scoped pilot you own, then a transfer of ownership with something reusable proposed. They never judge whether a plan is ambitious or wise.
"""
from __future__ import annotations

import re

from .text import Result, has_word_start, line_value, sections, whole_numbers, words

PERIOD_PHRASES = (r"\bdays?\s*\d+(?:\s*(?:to|-)\s*\d+)?", r"\b\d+\s*[- ]?days?\b", r"\b\d+\s+to\s+\d+\b")


def find(secs: dict[str, str], number: int) -> str | None:
    """The body of the section whose heading ends a period at `number`, such as Days 1 to 30 or 1 to 30 days."""
    for heading, body in secs.items():
        if re.search(rf"\bto\s*{number}\b", heading):
            return body
    return None


def parts(doc: str, cfg: dict) -> list[tuple[dict, str | None, str, str]]:
    secs = sections(doc)
    out = []
    for period in cfg["periods"]:
        body = find(secs, period["number"])
        out.append((period, body, line_value(body or "", "Outcome"), line_value(body or "", "Owner")))
    return out


def normal(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip(" .!;,")


def has_number(outcome: str, cfg: dict) -> bool:
    """A number that is not the count of days: the period phrases are taken out first."""
    low = outcome.lower()
    for pattern in PERIOD_PHRASES:
        low = re.sub(pattern, " ", low)
    return bool(whole_numbers(low)) or any(re.search(rf"\b{w}\b", low) for w in cfg["number_words"])


def rule_periods(items, cfg) -> Result:
    missing = []
    for period, body, outcome, owner in items:
        if body is None:
            missing.append(f"{period['name']} (no section)")
            continue
        for label, value in (("Outcome", outcome), ("Owner", owner)):
            if not value:
                missing.append(f"{period['name']} ({label})")
    return Result("periods", not missing, "three periods, each with an outcome and an owner" if not missing else "not filled in: " + ", ".join(missing))


def rule_measurable(items, cfg) -> Result:
    problems = []
    for period, _, outcome, _ in items:
        n = words(outcome)
        if n < cfg["min_outcome_words"]:
            problems.append(f"{period['name']} (needs at least {cfg['min_outcome_words']} words, has {n})")
        elif n > cfg["max_outcome_words"]:
            problems.append(f"{period['name']} (needs at most {cfg['max_outcome_words']} words: one outcome, not a list)")
        elif not has_number(outcome, cfg):
            problems.append(f"{period['name']} (no number besides the day count: how many, how much)")
    return Result("measurable", not problems, "each outcome has a number a stranger could count at the end of the period" if not problems else "; ".join(problems))


def rule_owners(items, cfg) -> Result:
    vague = [f"{period['name']} (nobody in particular)" for period, _, _, owner in items if owner and normal(owner) in cfg["vague_owners"]]
    empty = [f"{period['name']} (no owner)" for period, _, _, owner in items if not owner]
    problems = vague + empty
    return Result("owners", not problems, "every period has an owner who is somebody" if not problems else "; ".join(problems))


def rule_stages(items, cfg) -> Result:
    problems = [f"{period['name']} (says nothing about {period['theme_says']})" for period, _, outcome, _ in items if not has_word_start(outcome, period["theme"])]
    return Result("stages", not problems, "each period speaks of its stage" if not problems else "; ".join(problems))


def rule_distinct(items, cfg) -> Result:
    seen: dict[str, str] = {}
    for period, _, outcome, _ in items:
        key = normal(outcome)
        if key in seen:
            return Result("distinct", False, f"{seen[key]} and {period['name']} have the same outcome")
        seen[key] = period["name"]
    return Result("distinct", True, "the three outcomes are different")


def check(doc: str, cfg: dict) -> list[Result]:
    items = parts(doc, cfg)
    return [rule_periods(items, cfg), rule_measurable(items, cfg), rule_owners(items, cfg), rule_stages(items, cfg), rule_distinct(items, cfg)]
