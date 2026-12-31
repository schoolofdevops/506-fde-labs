"""The timeline of an incident, rebuilt from the span file. Pure functions over span records (the dicts in var/traces.jsonl): no
database, no page, no clock.

Two kinds of event are listed, in the order they started:
  a sync run          from its "connector sync" span and the list reads inside it (how many answered 429)
  a run of pages      consecutive page assists of one kind: a draft from a copy older than the limit, a draft refused for that reason,
                      another answer from an old copy, or an answer from a copy within the limit
"""
from __future__ import annotations

from ..observe.rules import STALE_AFTER_MINUTES

LIST_READ = "GET /tickets"


def count(n: int, word: str) -> str:
    """`1 minute`, `2 minutes`: the word is singular only when the count is exactly 1."""
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def page_kind(attrs: dict, limit: int) -> str:
    age = attrs.get("fde.copy_age_minutes")
    if attrs.get("fde.draft.blocked"):
        return "refused"
    if age is not None and age > limit:
        return "old-draft" if attrs.get("fde.ai.decision") == "draft" else "old-other"
    return "fresh"


def sync_row(span: dict, spans: list[dict]) -> dict:
    reads = [s for s in spans if s["correlation_id"] == span["correlation_id"] and s["boundary"] == "connector" and s["name"] == LIST_READ]
    throttled = sum(1 for s in reads if s["attrs"].get("http.response.status_code") == 429)
    if span["status"] == "error":
        result = f"failed: {throttled} of {count(len(reads), 'list read')} answered 429"
    else:
        result = f"ok: {count(span['attrs'].get('fde.sync.records', 0), 'ticket')} read"
    return {"at_us": span["start_us"], "what": f"sync run {span['correlation_id']}", "boundary": "connector", "result": result}


def page_row(kind: str, group: list[dict], limit: int) -> dict:
    n, oldest = len(group), max((s["attrs"].get("fde.copy_age_minutes") or 0) for s in group)
    pages = count(n, "page")
    what, result = {
        "old-draft": (f"{pages} offered a draft", f"copy older than {count(limit, 'minute')} (oldest {oldest})"),
        "refused": (f"{pages} refused a draft", f"copy older than {count(limit, 'minute')} (oldest {oldest}): evidence only"),
        "old-other": (f"{pages} answered with no draft", f"copy older than {count(limit, 'minute')} (oldest {oldest}): a person decides"),
        "fresh": (f"{pages} answered", f"copy within {count(limit, 'minute')}"),
    }[kind]
    return {"at_us": group[0]["start_us"], "what": what, "boundary": "api", "result": result}


def build(spans: list[dict], limit: int = STALE_AFTER_MINUTES) -> list[dict]:
    """The events as rows {at_us, what, boundary, result}, oldest first."""
    ordered = sorted(spans, key=lambda s: s["start_us"])
    rows = [sync_row(s, ordered) for s in ordered if s["name"] == "connector sync"]
    group: list[dict] = []
    kind = None
    for s in [s for s in ordered if s["name"] == "assist" and s["boundary"] == "api"]:
        k = page_kind(s["attrs"], limit)
        if group and k != kind:
            rows.append(page_row(kind, group, limit))
            group = []
        kind = k
        group.append(s)
    if group:
        rows.append(page_row(kind, group, limit))
    return sorted(rows, key=lambda r: r["at_us"])


def render(rows: list[dict], limit: int = STALE_AFTER_MINUTES) -> str:
    if not rows:
        return "no sync run and no assisted page in the trace file"
    t0 = rows[0]["at_us"]
    lines = [f"Timeline from the trace file (a copy older than {count(limit, 'minute')} is stale)", "",
             f"{'elapsed':>9}  {'boundary':<11}{'what':<40}result"]
    lines += [f"{(r['at_us'] - t0) / 1e6:>8.1f}s  {r['boundary']:<11}{r['what']:<40}{r['result']}" for r in rows]
    return "\n".join(lines)
