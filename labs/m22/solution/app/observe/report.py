"""Read the span file and turn it into a tree, a list of requests and the measures. Pure functions over span records
(the dicts in var/traces.jsonl): no database, no page, no clock. The command line in __main__.py supplies the rest.

Every number the report prints is counted from spans, so there is one source, and a restart of the page loses nothing.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from ..evals.report import percentile
from . import rules
from .tracing import BOUNDARIES

TABLE_WIDTHS = (22, 16)


def load(path) -> list[dict]:
    """Every span in the file, in the order they were written. A missing file is no spans; a half-written line is skipped."""
    p = Path(path)
    if not p.is_file():
        return []
    spans = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            spans.append(json.loads(line))
        except ValueError:
            continue
    return spans


def for_correlation(spans: list[dict], correlation_id: str) -> list[dict]:
    return [s for s in spans if s["correlation_id"] == correlation_id]


def by_trace(spans: list[dict]) -> dict[str, list[dict]]:
    """The spans grouped by trace id, the trace that started first first."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for s in spans:
        groups[s["trace_id"]].append(s)
    return dict(sorted(groups.items(), key=lambda kv: min(s["start_us"] for s in kv[1])))


def tree(spans: list[dict]) -> list[tuple[int, dict]]:
    """(depth, span) in reading order: a parent, then its children by start time. A span whose parent is not in `spans` is a root."""
    ids = {s["span_id"] for s in spans}
    children: dict[str | None, list[dict]] = defaultdict(list)
    for s in spans:
        children[s["parent_id"] if s["parent_id"] in ids else None].append(s)
    out: list[tuple[int, dict]] = []

    def walk(parent: str | None, depth: int) -> None:
        for s in sorted(children.get(parent, []), key=lambda s: s["start_us"]):
            out.append((depth, s))
            walk(s["span_id"], depth + 1)

    walk(None, 0)
    return out


def render_trace(correlation_id: str, spans: list[dict]) -> str:
    traces = by_trace(spans)
    seen = [b for b in BOUNDARIES if any(s["boundary"] == b for s in spans)]
    lines = [f"correlation id {correlation_id}: {len(traces)} trace{'' if len(traces) == 1 else 's'}, {len(spans)} spans, "
             f"boundaries: {', '.join(seen) or 'none'}"]
    for trace_id, group in traces.items():
        t0 = min(s["start_us"] for s in group)
        lines += ["", f"trace {trace_id[:8]}", f"{'boundary':<11}{'span':<46}{'start ms':>9}{'took ms':>9}  status"]
        for depth, s in tree(group):
            name = ("  " * depth + s["name"])[:45]
            lines.append(f"{s['boundary']:<11}{name:<46}{(s['start_us'] - t0) / 1000:>9.1f}{s['duration_ms']:>9.1f}  {s['status']}")
    return "\n".join(lines)


def render_traces(spans: list[dict], limit: int = 10) -> str:
    """One row per correlation id, the newest first."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for s in spans:
        if s["correlation_id"]:
            groups[s["correlation_id"]].append(s)
    newest = sorted(groups.items(), key=lambda kv: -max(s["start_us"] for s in kv[1]))[:limit]
    lines = [f"{'correlation id':<30}{'traces':>7}{'spans':>7}  {'boundaries':<44}{'took ms':>9}"]
    for cid, group in newest:
        first = min(s["start_us"] for s in group)
        last = max(s["start_us"] + int(s["duration_ms"] * 1000) for s in group)
        seen = ", ".join(b for b in BOUNDARIES if any(s["boundary"] == b for s in group))
        lines.append(f"{cid[:29]:<30}{len({s['trace_id'] for s in group}):>7}{len(group):>7}  {seen:<44}{(last - first) / 1000:>9.1f}")
    return "\n".join(lines)


def requests(spans: list[dict]) -> list[dict]:
    """The page's own request spans: the api boundary, with a status code."""
    return [s for s in spans if s["boundary"] == "api" and "http.response.status_code" in s["attrs"]]


def measures(spans: list[dict], stale: int | None, synced: int | None) -> dict:
    """The numbers the report prints and the alert reads. `stale` and `synced` come from the database (None: it could not be read)."""
    reqs = requests(spans)
    times = [round(s["duration_ms"]) for s in reqs]
    errors = sum(1 for s in reqs if s["attrs"]["http.response.status_code"] >= 500)
    models = [s for s in spans if s["boundary"] == "model"]
    assists = [s for s in spans if s["boundary"] == "api" and s["name"] == "assist"]
    outcomes = Counter(s["attrs"]["fde.draft.outcome"] for s in reqs
                       if "fde.draft.outcome" in s["attrs"] and s["attrs"]["http.response.status_code"] < 400)
    offered = sum(1 for s in assists if s["attrs"].get("fde.ai.decision") == "draft")
    return {
        "requests": len(reqs), "errors": errors,
        "availability_pct": round(100 * (len(reqs) - errors) / len(reqs), 1) if reqs else None,
        "p50_ms": percentile(times, 50), "p95_ms": percentile(times, 95),
        "stale": stale, "synced": synced,
        "model_calls": len(models), "model_no_answer": sum(1 for s in models if s["attrs"].get("fde.model.fallback")),
        "spend_units": sum(int(s["attrs"].get("fde.model.cost_units", 0)) for s in models),
        "assists": len(assists), "abstentions": len(assists) - offered, "drafts_offered": offered,
        "accepted": outcomes["accepted"], "edited": outcomes["edited"], "rejected": outcomes["rejected"],
    }


def alert_input(m: dict) -> dict:
    """The part of the measures the alert rule reads. Without a stale count the stale check is skipped (synced 0)."""
    known = m["stale"] is not None and m["synced"] is not None
    return {"requests": m["requests"], "errors": m["errors"], "p95_ms": m["p95_ms"],
            "stale": m["stale"] if known else 0, "synced": m["synced"] if known else 0}


def boundary_rows(spans: list[dict]) -> list[dict]:
    rows = []
    for b in BOUNDARIES:
        times = [round(s["duration_ms"]) for s in spans if s["boundary"] == b]
        rows.append({"boundary": b, "spans": len(times), "p50_ms": percentile(times, 50), "p95_ms": percentile(times, 95)})
    return rows


def category_rows(spans: list[dict]) -> list[dict]:
    """Per ticket category: assist runs, drafts offered, abstentions, and what the analysts did with the drafts."""
    cats: dict[str, Counter] = defaultdict(Counter)
    for s in spans:
        category = s["attrs"].get("fde.category", "unknown")
        if s["boundary"] == "api" and s["name"] == "assist":
            cats[category]["assisted"] += 1
            cats[category]["offered" if s["attrs"].get("fde.ai.decision") == "draft" else "abstained"] += 1
        elif s["boundary"] == "api" and "fde.draft.outcome" in s["attrs"] and s["attrs"].get("http.response.status_code", 500) < 400:
            cats[category][s["attrs"]["fde.draft.outcome"]] += 1
    return [{"category": c, **{k: cats[c][k] for k in ("assisted", "offered", "abstained", "accepted", "edited", "rejected")}}
            for c in sorted(cats)]


def render_categories(rows: list[dict]) -> str:
    lines = [f"{'category':<16}{'assisted':>9}{'offered':>9}{'abstained':>10}{'accepted':>9}{'edited':>8}{'rejected':>9}"]
    lines += [f"{r['category']:<16}{r['assisted']:>9}{r['offered']:>9}{r['abstained']:>10}{r['accepted']:>9}{r['edited']:>8}{r['rejected']:>9}" for r in rows]
    return "\n".join(lines)


def render_report(m: dict, rows: list[dict], hours_later: int = 0) -> str:
    def line(name: str, value: str, how: str) -> str:
        return f"{name:<{TABLE_WIDTHS[0]}}{value:<{TABLE_WIDTHS[1]}}{how}"

    clock = f", clock moved {hours_later} hours forward" if hours_later else ""
    avail = f"{m['availability_pct']}%" if m["availability_pct"] is not None else "-"
    stale = f"{m['stale']} of {m['synced']}" if m["stale"] is not None else "unknown"
    lines = [f"Measures from the spans in the trace file{clock}", "",
             line("measure", "value", "how it is counted"),
             line("requests", str(m["requests"]), "page requests that got an answer (health checks left out)"),
             line("availability", avail, "requests without a server error (5xx), of all requests"),
             line("page time p50", f"{m['p50_ms']} ms", "the middle request, measured by the page's own span"),
             line("page time p95", f"{m['p95_ms']} ms", "95 of every 100 requests were at least this fast (nearest rank)"),
             line("stale tickets", stale, f"synced copies older than {rules.STALE_AFTER_MINUTES} minutes, read from the database"),
             line("model calls", str(m["model_calls"]), f"calls to the model endpoint; {m['model_no_answer']} got no answer"),
             line("model spend", f"{m['spend_units']} units", "tokens in plus tokens out, as the endpoint counted them"),
             line("abstentions", f"{m['abstentions']} of {m['assists']}", "assist runs that gave no draft (a person decides, or no model answer)"),
             line("drafts offered", str(m["drafts_offered"]), "assist runs that ended in a draft"),
             line("drafts accepted", str(m["accepted"]), f"analyst pressed Use as is; edited {m['edited']}, rejected {m['rejected']}"),
             "", "Where the time went, by boundary (a span's time includes the spans inside it)",
             f"{'boundary':<12}{'spans':>7}{'p50 ms':>9}{'p95 ms':>9}"]
    lines += [f"{r['boundary']:<12}{r['spans']:>7}{r['p50_ms']:>9}{r['p95_ms']:>9}" for r in rows]
    return "\n".join(lines)
