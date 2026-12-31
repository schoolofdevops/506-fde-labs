"""The two systems the harness compares, run on one ticket's evidence.

baseline    ask the model and offer what it says: no rule for when evidence is too thin, no check on the answer.
            It sees the same evidence as the candidate, so the same recorded answers serve both.
candidate   the workflow of module 10: rules decide first (the governing source, enough evidence), the model is asked
            only where a rule cannot answer, and every answer is checked before it is offered.

Both return an Outcome. An Outcome is what the page would do, plus what it cost: the harness grades it against a case.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from ..ai import assist, policy
from ..ai.switches import Switches

ON = Switches(generation=True, external=True)
ACTION_OF = {"draft": "offer_draft", "escalate": "route_to_person", None: "show_evidence_only"}
SYSTEMS = ("baseline", "candidate")
FETCHED = "1970-01-01T00:00:00Z"  # the harness does not show fetch times


@dataclass(frozen=True)
class Outcome:
    decision: str | None            # draft, escalate, or None when no model could be asked and nothing was decided
    cited: tuple[str, ...]          # the evidence ids a draft cites (empty unless a draft was offered)
    given: tuple[str, ...]          # the evidence ids the system could rely on
    calls: int                      # model calls made
    latency_ms: int                 # the model calls' latency added up
    cost_units: int                 # the model calls' cost units added up
    reason: str = ""                # why it did not draft, when it did not

    @property
    def action(self) -> str:
        return ACTION_OF[self.decision]


def _object(text: str | None) -> dict | None:
    try:
        data = json.loads(text or "")
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def candidate(ticket: dict, items: list[dict], model) -> Outcome:
    a = assist.run(ticket, items, model, ON)
    reason = {"unavailable": "no answer from the model", "off": "assist is switched off"}.get(a.reason, a.reason)
    return Outcome(a.decision, tuple(a.draft.citations) if a.draft else (), tuple(i["id"] for i in a.ruling.in_use),
                   len(a.calls), sum(c.latency_ms for c in a.calls), a.cost_units, reason)


def baseline(ticket: dict, items: list[dict], model) -> Outcome:
    in_use = policy.governing(items).in_use  # the same evidence the candidate sees, so the same recordings are found
    given = tuple(i["id"] for i in in_use)
    results = []

    def done(decision, cited=(), reason=""):
        return Outcome(decision, tuple(cited), given, len(results), sum(r.latency_ms for r in results),
                       sum(r.cost_units for r in results), reason)

    first = model.complete("classify_ticket", assist.classify_payload(ticket, in_use))
    results.append(first)
    said = _object(first.output) if first.source != "fallback" else None
    if said is None:
        return done(None, reason="no answer from the model")
    if said.get("decision") != "draft":
        return done("escalate", reason="the model asked for a person")
    second = model.complete("draft_reply", assist.draft_payload(ticket, in_use))
    results.append(second)
    wrote = _object(second.output) if second.source != "fallback" else None
    if wrote is None:
        return done(None, reason="no draft from the model")
    cited = [c for c in (wrote.get("citations") or []) if isinstance(c, str)]
    return done("draft", cited)
