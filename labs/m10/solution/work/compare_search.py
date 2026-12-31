"""Compare two ways of finding the help article for a ticket, on the same twenty tickets.

Run from labs/fde-lab/:   uv run python m10/compare_search.py          (add --json for one line of numbers)

Each case in m10/search_cases.json has the customer's own wording (synthetic) and the article a support lead says
is the right one. A search "finds" the article when it is among its first three results. Nothing here calls a model
and nothing needs to be running: the articles come from app/evidence/seed.py.

keyword   the rule from the ticket page: an article matches when one of its keywords is a whole word of the wording
ranked    BM25, the scoring that most search engines start from: every word of the wording is looked for in the
          article's title, summary and keywords; rare words count for more, and long articles do not win by length
"""
import json
import math
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.evidence import seed  # noqa: E402

TODAY = date(2026, 11, 1)  # the lab's fixed "today"
TOP = 3


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def articles() -> list[dict]:
    """The newest version of each article that is in force today."""
    newest = {}
    for d in seed.DOCUMENTS:
        if d["effective_date"] <= TODAY and (d["doc_id"] not in newest or d["version"] > newest[d["doc_id"]]["version"]):
            newest[d["doc_id"]] = d
    return list(newest.values())


def keyword(wording: str, docs: list[dict]) -> list[str]:
    """Article ids whose keyword list has a whole word of the wording, in id order."""
    said = set(words(wording))
    return sorted(d["doc_id"] for d in docs if any(k.strip() in said for k in d["keywords"].split(",")))[:TOP]


def ranked(wording: str, docs: list[dict], k1: float = 1.5, b: float = 0.75) -> list[str]:
    """Article ids by BM25 score, best first. An article that shares no word with the wording is left out."""
    texts = {d["doc_id"]: words(f"{d['title']} {d['summary']} {d['keywords']}") for d in docs}
    average = sum(len(t) for t in texts.values()) / len(texts)
    scores = {}
    for doc_id, text in texts.items():
        score = 0.0
        for word in set(words(wording)):
            in_this = text.count(word)
            if in_this == 0:
                continue
            holding = sum(1 for t in texts.values() if word in t)                       # how many articles have the word
            rarity = math.log(1 + (len(texts) - holding + 0.5) / (holding + 0.5))        # a rare word counts for more
            score += rarity * in_this * (k1 + 1) / (in_this + k1 * (1 - b + b * len(text) / average))
        if score > 0:
            scores[doc_id] = score
    return sorted(scores, key=lambda doc_id: (-scores[doc_id], doc_id))[:TOP]


def main(argv: list[str]) -> int:
    cases = json.loads((Path(__file__).with_name("search_cases.json")).read_text(encoding="utf-8"))
    docs = articles()
    hits = {"keyword": 0, "ranked": 0}
    rows = []
    for c in cases:
        found = {"keyword": keyword(c["wording"], docs), "ranked": ranked(c["wording"], docs)}
        marks = {name: c["expect"] in ids for name, ids in found.items()}
        for name, hit in marks.items():
            hits[name] += hit
        rows.append((c["ticket_id"], c["expect"], marks["keyword"], marks["ranked"], c["wording"]))
    if "--json" in argv:
        print(json.dumps({"cases": len(cases), **hits}))
        return 0
    print(f"{'ticket':<10} {'right one':<9} {'keyword':<8} {'ranked':<7} wording")
    for ticket_id, expect, k, r, wording in rows:
        print(f"{ticket_id:<10} {expect:<9} {'found' if k else '-':<8} {'found' if r else '-':<7} {wording}")
    print(f"\nkeyword found the right article for {hits['keyword']} of {len(cases)} tickets")
    print(f"ranked  found the right article for {hits['ranked']} of {len(cases)} tickets")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
