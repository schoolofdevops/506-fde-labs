"""Is an acceptance test specific enough to agree on? Eight rules, each with a reason that never gives the answer. Pure: text in, results out.

The rules are data (packs/purchasing/docs/practical.rules.json). The baselines are passed in: the command reads them from the ERP.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

LABELS = ("Decision to improve", "Measure", "Pass condition", "Unit of measure", "Budget limit")


@dataclass(frozen=True)
class Result:
    id: str
    ok: bool
    why: str


def sections(text: str) -> dict[str, str]:
    """Each `##` heading (lower case) with the text under it; comments removed."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    found: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        m = re.match(r"^##\s+(.*?)\s*$", line)
        if m:
            current = m.group(1).strip().lower()
            found[current] = []
        elif current is not None:
            found[current].append(line)
    return {k: "\n".join(v).strip() for k, v in found.items()}


def numbers(text: str) -> list[int]:
    return [int(t.replace(",", "")) for t in re.findall(r"\d[\d,]*\d|\d", text)]


def evaluate(text: str, baselines: dict[str, int], rules: dict) -> list[Result]:
    secs = sections(text)
    get = lambda label: secs.get(label.lower(), "")  # noqa: E731
    out: list[Result] = []

    empty = [label for label in LABELS if not get(label)]
    out.append(Result("fields", not empty, "all five sections have text" if not empty else "empty section: " + ", ".join(empty)))

    decision = get("Decision to improve").lower()
    hit = next((w for w in rules["decision_words"] if w in decision), None)
    out.append(Result("decision", hit is not None, f"names a decision ({hit})" if hit else
                      "name one decision the buyer makes (" + ", ".join(rules["decision_words"]) + "), not a goal or a department"))

    measure_text = get("Measure").lower()
    measure = next((m for m in rules["measures"] if m in measure_text), None)
    out.append(Result("measure", measure is not None, f"names a measure the data holds ({measure})" if measure else
                      "name a measure the ERP data can show today, as `uv run python -m app.practical baseline` names it"))

    condition = get("Pass condition")
    base = baselines.get(measure) if measure else None
    if base is None:
        out.append(Result("baseline", False, "needs a measure first"))
    else:
        out.append(Result("baseline", base in numbers(condition), "quotes today's figure for the measure" if base in numbers(condition) else
                          "the pass condition must quote today's figure for the measure, as `practical baseline` prints it"))
    words = "|".join(re.escape(w) for w in rules["target_words"])
    m = re.search(rf"(?:{words})\s+(\d[\d,]*)", condition.lower())
    target = int(m.group(1).replace(",", "")) if m else None
    if base is None:
        out.append(Result("target", False, "needs a measure first"))
    else:
        ok = target is not None and target < base
        out.append(Result("target", ok, "says how far the figure must fall" if ok else
                          "say how far it must fall, lower than today's figure, as: at most N"))

    unit = get("Unit of measure").lower()
    has_piece = any(re.search(rf"\b{re.escape(w)}\b", unit) for w in rules["piece_words"])
    ok = rules["pack_word"] in unit and has_piece and bool(numbers(unit))
    out.append(Result("unit", ok, "says what a case is in pieces" if ok else
                      f"say what a {rules['pack_word']} is in pieces, with a number: the supplier and the warehouse may not count the same way"))

    ok = rules["budget_figure"] in numbers(get("Budget limit"))
    out.append(Result("budget", ok, "states the buyer's money limit" if ok else "state the money limit the buyer gave you, with its figure"))

    promise = re.search(rules["promise_pattern"], re.sub(r"<!--.*?-->", "", text, flags=re.S).lower())
    out.append(Result("promise", promise is None, "promises nothing the data cannot show" if not promise else
                      f"promises something the data cannot show ({promise.group(0)}): say how far, not that it goes away"))
    return out
