"""The five rules for your explanation of the failing test. Pure: text in, results out.

The explanation is read against the real cause: the test that failed and the two numbers its assertion printed, the field the ERP changed, what that field looks
like now, what the reader did with it, the fix, and how you know. The numbers are counted from the changed answer and never typed into a lab file. A reason says
what is missing. It never writes the sentence.
"""
from __future__ import annotations

import re

from .text import Result, has_any, section, sections, words

LABELS = ("failed", "cause", "fix", "proof", "short")


def normal(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower())


def real_numbers() -> tuple[int, int]:
    """(what a reader that calls bool() on the field counts, what the ERP's own data says) for the changed answer: every order against the flagged ones."""
    from ..exercise.answer import changed_answer
    records = changed_answer()["orders"]
    return len({r["po_id"] for r in records}), len({r["po_id"] for r in records if r["expedited"] == "Y"})


def number_in(text: str, n: int) -> bool:
    return re.search(rf"(?<![\d,.]){n}(?![\d,]|\.\d)", text) is not None


def rule_failed(doc: str, got: int, expected: int, cfg: dict) -> Result:
    body = section(doc, "What failed")
    names = [t for t in cfg["failing_tests"] if t in normal(body)]
    if names or (number_in(body, got) and number_in(body, expected)):
        return Result("failed", True, "it names the test that failed or the two values its assertion printed")
    return Result("failed", False, "What failed does not name a test that failed, or the two values its assertion printed")


def rule_cause(doc: str, cfg: dict) -> Result:
    body = section(doc, "Why it failed")
    missing = []
    if not has_any(body, cfg["field"]):
        missing.append("it does not name the field that changed")
    if not has_any(body, cfg["now_looks_like"]):
        missing.append("it does not say what the field looks like now")
    if not has_any(body, cfg["mechanism"]):
        missing.append("it does not say what the code did with it")
    return Result("cause", not missing, "it names the field, what it looks like now and what the code did with it" if not missing else "; ".join(missing))


def rule_fix(doc: str, cfg: dict) -> Result:
    body = section(doc, "The fix")
    missing = []
    if not has_any(body, cfg["fix_actions"]):
        missing.append("it does not say what the reader does with the value now")
    if not has_any(body, [cfg["fix_value"]]):
        missing.append("it does not name the value the reader has to understand")
    return Result("fix", not missing, "it says what the reader does and with which value" if not missing else "; ".join(missing))


def rule_proof(doc: str, cfg: dict) -> Result:
    body = section(doc, "How I know")
    missing = []
    if not has_any(body, cfg["proof_test"]):
        missing.append("it does not name a test")
    if not has_any(body, cfg["proof_old"]):
        missing.append("it does not say what happens to the old answer")
    return Result("proof", not missing, "it names a test and the old answer" if not missing else "; ".join(missing))


def rule_short(doc: str, cfg: dict) -> Result:
    found = sections(doc)
    short, total = [], 0
    for label, least in cfg["sections"]:
        n = words(found.get(label.lower(), ""))
        total += n
        if n < least:
            short.append(f"{label} ({n} of {least} words)")
    if short:
        return Result("short", False, "too little under: " + ", ".join(short))
    if total > cfg["max_words"]:
        return Result("short", False, f"over {cfg['max_words']} words ({total} in all): say it shorter")
    return Result("short", True, f"every part has text and the whole is {total} words")


def check(doc: str, got: int, expected: int, cfg: dict) -> list[Result]:
    return [rule_failed(doc, got, expected, cfg), rule_cause(doc, cfg), rule_fix(doc, cfg), rule_proof(doc, cfg), rule_short(doc, cfg)]
