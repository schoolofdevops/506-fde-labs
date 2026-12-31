"""Which help articles go with a ticket. A fixed rule, so the same ticket always gets the same articles."""
from __future__ import annotations

import re
from datetime import date

AUTHORITY_ORDER = {"policy": 0, "runbook": 1, "past_resolution": 2}  # strongest first
MAX_ARTICLES = 3


def match_documents(rows: list[dict], category: str, subject: str, on_date: date, limit: int = MAX_ARTICLES) -> list[dict]:
    """Pick the articles for one ticket from `rows` (one row per article version).

    1. Use only versions that were in force on `on_date`, and for each article only the newest of those.
    2. An article matches when its category is the ticket's category, or when one of its keywords is a whole word
       of the subject (any case).
    3. Category matches come first, then the stronger authority (policy, runbook, past_resolution), then the id.
    4. Return at most `limit` articles.
    """
    newest: dict[str, dict] = {}
    for row in rows:
        if row["effective_date"] <= on_date and (row["doc_id"] not in newest or row["version"] > newest[row["doc_id"]]["version"]):
            newest[row["doc_id"]] = row
    words = set(re.findall(r"[a-z0-9]+", subject.lower()))
    found = []
    for row in newest.values():
        same_category = row["category"] == category
        if same_category or any(k.strip() in words for k in row["keywords"].split(",")):
            found.append((not same_category, AUTHORITY_ORDER[row["authority"]], row["doc_id"], row))
    return [row for *_, row in sorted(found, key=lambda f: f[:3])][:limit]
