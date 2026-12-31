"""`fde ask`: interview cards with trigger matching and an append-only log."""
from __future__ import annotations

import os
import re
from datetime import datetime, timezone

from .errors import UsageError
from .matching import matches, normalise
from .packs import load_person
from .paths import deliverables_dir, rel

DEFAULT_FALLBACK = "I am not sure how to answer that. Could you ask it a different way?"
_FACT_TAG = re.compile(r"<!-- facts: ([^>]*?) -->")


def now() -> str:
    return os.environ.get("FDE_NOW") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log_path(pack: str):
    return deliverables_dir(pack) / "interview-log.md"


def revealed_so_far(pack: str) -> set[str]:
    p = log_path(pack)
    if not p.exists():
        return set()
    ids: set[str] = set()
    for m in _FACT_TAG.finditer(p.read_text(encoding="utf-8")):
        ids.update(x.strip() for x in m.group(1).split(",") if x.strip())
    return ids


def answer(pack: str, person: str, question: str) -> tuple[str, list[str]]:
    """Return the text to print and the ids of the facts it reveals. Writes nothing."""
    card = load_person(pack, person)
    words = normalise(question)
    seen = revealed_so_far(pack)
    hits = []
    for fact in card.get("facts", []):
        if not any(matches(t, words) for t in fact.get("triggers", [])):
            continue
        if any(req not in seen for req in fact.get("after", [])):
            continue
        hits.append(fact)
    if hits:
        return " ".join(f["answer"] for f in hits), [f["id"] for f in hits]
    fallbacks = card.get("fallback") or [DEFAULT_FALLBACK]
    if isinstance(fallbacks, str):
        fallbacks = [fallbacks]
    return fallbacks[0], []


def ask(pack: str, person: str, question: str) -> str:
    if not question.strip():
        raise UsageError("the question is empty")
    text, fact_ids = answer(pack, person, question)
    name = load_person(pack, person).get("name", person)
    path = log_path(pack)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", encoding="utf-8") as f:  # append only: earlier entries are never rewritten
        if new:
            f.write(f"# Interview log: {pack}\n\nEvery question and answer is added here by `fde ask`. Do not edit earlier entries.\n")
        f.write(f"\n## {now()} {person}\n\n**Q:** {question.strip()}\n\n**A ({name}):** {text}\n\n<!-- facts: {', '.join(fact_ids)} -->\n")
    return f"{name}: {text}\n\n(logged in {rel(path)})"
