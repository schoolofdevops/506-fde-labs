"""The counts, the sorted sessions, the fingerprint table and the replay. Pure functions over stored sessions (a session is
{analyst, ticket, events}) and over a `classify` function passed in, so a test can use a reference rule and the report never
depends on what the learner has written. The command line in __main__.py supplies the database, the page and the spans.
"""
from __future__ import annotations

from collections import Counter

from . import layout
from .rules import REWRITE_PCT

PATTERNS = ("used", "trust", "placement", "not_eligible")
SHOWN = ("used", "trust", "placement")   # the three patterns that have a draft behind them
OUTCOMES = (("draft_accepted", "used as is"), ("draft_edited", "used with edits"), ("draft_rejected", "not used"))
SAYS = {
    "opened": "opened the ticket", "evidence_clicked": "followed an evidence link", "assist_in_view": "the assist came into view",
    "assist_opened": "opened the draft", "typed": "started typing the reply", "draft_discarded": "discarded the draft",
}
BLOCK_NAME = {"ticket": "the ticket history", "evidence": "the evidence panel", "note": "the note box", "assist": "the assist"}


def offered(events: list[dict]) -> bool:
    """True when the page offered a draft in this session (the first event says so)."""
    return bool(events and events[0].get("draft_offered"))


def evidence_first(events: list[dict]) -> bool | None:
    """True when an evidence link was followed before the draft was opened; None when the draft was never opened."""
    opened = layout.first_time(events, "assist_opened")
    if opened is None:
        return None
    link = layout.first_time(events, "evidence_clicked")
    return link is not None and link < opened


def discarded_or_rewrote(events: list[dict]) -> bool:
    used = [e for e in events if e["event"] == "draft_used"]
    return any(e["event"] == "draft_discarded" for e in events) or bool(used and used[0]["edit_pct"] > REWRITE_PCT)


def label_all(sessions: list[dict], classify) -> list[tuple[dict, str]]:
    return [(s, classify(s["events"])) for s in sessions]


def build(sessions: list[dict], classify) -> dict:
    """Counts per analyst and per pattern, and the fingerprint of each pattern over the sessions where a draft was offered."""
    labelled = label_all(sessions, classify)
    by_analyst: dict[str, Counter] = {}
    for s, label in labelled:
        by_analyst.setdefault(s["analyst"], Counter())[label] += 1
    totals = Counter(label for _, label in labelled)
    prints = {}
    for pattern in SHOWN:
        group = [s["events"] for s, label in labelled if label == pattern and offered(s["events"])]
        timing = Counter(layout.view_timing(e) for e in group)
        opened = [e for e in group if layout.first_time(e, "assist_opened") is not None]
        prints[pattern] = {"sessions": len(group), "before": timing["before"], "after": timing["after"], "never": timing["never"],
                           "opened": len(opened), "evidence_first": sum(1 for e in opened if evidence_first(e)),
                           "discarded_or_rewrote": sum(1 for e in group if discarded_or_rewrote(e))}
    return {"sessions": len(sessions), "analysts": len(by_analyst), "eligible": sum(1 for s in sessions if offered(s["events"])),
            "patterns": {p: totals[p] for p in PATTERNS}, "by_analyst": {a: {p: c[p] for p in PATTERNS} for a, c in by_analyst.items()},
            "fingerprints": prints}


def replay(sessions: list[dict], classify, placement: str) -> dict:
    """For the sessions where a draft was offered: how many had the assist in view before the first keystroke, as recorded and
    with the blocks in the order `placement` names. Per pattern, as [in view, sessions]."""
    rows: dict[str, dict[str, list[int]]] = {"recorded": {}, "replay": {}}
    for s, label in label_all(sessions, classify):
        if not offered(s["events"]):
            continue
        for key, where in (("recorded", layout.RECORDED), ("replay", placement)):
            cell = rows[key].setdefault(label, [0, 0])
            cell[0] += layout.in_view_before_typing(s["events"], where)
            cell[1] += 1
    for key in rows:
        rows[key]["all"] = [sum(c[0] for c in rows[key].values()), sum(c[1] for c in rows[key].values())]
    return {"placement": placement, **rows}


def usage_by_analyst(counts: dict[tuple[str, str], int], analysts: list[str]) -> list[dict]:
    """The application's own counts per analyst from the usage events: {(actor, event): n}."""
    rows = []
    for a in analysts:
        n = lambda e: counts.get((a, e), 0)  # noqa: E731
        pressed = sum(n(e) for e, _ in OUTCOMES)
        rows.append({"analyst": a, "pages": n("exposed"), "offered": n("draft_offered"), "used_as_is": n("draft_accepted"),
                     "used_with_edits": n("draft_edited"), "not_used": n("draft_rejected"), "no_button": n("draft_offered") - pressed})
    return rows


def usage_total(rows: list[dict]) -> dict:
    return {k: sum(r[k] for r in rows) for k in ("pages", "offered", "used_as_is", "used_with_edits", "not_used", "no_button")}


def figures(doc) -> set[int]:
    """Every whole number that appears in a report document (a nested dict or list): what a written plan may quote."""
    if isinstance(doc, bool):
        return set()
    if isinstance(doc, int):
        return {doc}
    if isinstance(doc, dict):
        return set().union(*(figures(v) for v in doc.values())) if doc else set()
    if isinstance(doc, (list, tuple)):
        return set().union(*(figures(v) for v in doc)) if doc else set()
    return set()


# --- tables -------------------------------------------------------------------------------------------------

def render_usage(rows: list[dict]) -> str:
    total = usage_total(rows)
    lines = [f"{'analyst':<10}{'pages opened':>14}{'drafts offered':>16}{'used as is':>12}{'used with edits':>17}{'not used':>10}{'no button':>11}"]
    for r in rows + [{"analyst": "all", **total}]:
        lines.append(f"{r['analyst']:<10}{r['pages']:>14}{r['offered']:>16}{r['used_as_is']:>12}{r['used_with_edits']:>17}{r['not_used']:>10}{r['no_button']:>11}")
    return "\n".join(lines)


def render_patterns(built: dict) -> str:
    lines = [f"{'analyst':<10}{'sessions':>9}{'used':>6}{'trust':>7}{'placement':>11}{'not eligible':>14}"]
    for a, c in built["by_analyst"].items():
        lines.append(f"{a:<10}{sum(c.values()):>9}{c['used']:>6}{c['trust']:>7}{c['placement']:>11}{c['not_eligible']:>14}")
    t = built["patterns"]
    lines.append(f"{'all':<10}{built['sessions']:>9}{t['used']:>6}{t['trust']:>7}{t['placement']:>11}{t['not_eligible']:>14}")
    return "\n".join(lines)


def render_fingerprints(built: dict) -> str:
    lines = [f"{'pattern':<11}{'sessions':>9}{'view before typing':>20}{'view after typing':>19}{'never in view':>15}{'draft opened':>14}"
             f"{'evidence first':>16}{'discarded or rewrote':>22}"]
    for p in SHOWN:
        f = built["fingerprints"][p]
        first = f"{f['evidence_first']} of {f['opened']}" if f["opened"] else "-"
        lines.append(f"{p:<11}{f['sessions']:>9}{f['before']:>20}{f['after']:>19}{f['never']:>15}{f['opened']:>14}{first:>16}{f['discarded_or_rewrote']:>22}")
    return "\n".join(lines)


def render_replay(result: dict) -> str:
    rec, rep = result["recorded"], result["replay"]
    lines = [f"{'sessions with a draft offered':<34}{'as recorded':>12}{'replay: ' + result['placement']:>24}"]
    for key, name in (("all", "assist in view before typing"), ("used", "  of the used sessions"), ("trust", "  of the low trust sessions"),
                      ("placement", "  of the poor placement sessions")):
        a, b = rec.get(key, [0, 0]), rep.get(key, [0, 0])
        lines.append(f"{name:<34}{str(a[0]) + ' of ' + str(a[1]):>12}{str(b[0]) + ' of ' + str(b[1]):>24}")
    return "\n".join(lines)


def describe(e: dict) -> str:
    name = e["event"]
    if name == "draft_used":
        return f"sent the draft with {e['edit_pct']} percent of its words changed"
    if name == "sent":
        return f"sent the reply; scrolled as far as {BLOCK_NAME[layout.reached([e])]}"
    return SAYS.get(name, name)


def render_session(analyst: str, ticket: str, events: list[dict], label: str) -> str:
    lines = [f"{analyst} on {ticket}: the page offered a draft: {'yes' if offered(events) else 'no'}", f"{'at (s)':>7}  what happened"]
    lines += [f"{e['t_s']:>7}  {describe(e)}" for e in events]
    lines.append(f"your rule says: {label}")
    return "\n".join(lines)
