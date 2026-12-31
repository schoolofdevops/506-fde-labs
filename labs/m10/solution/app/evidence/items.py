"""Puts the four sources together for one ticket, as evidence items the page can show.

An evidence item: id (ev-<source>-<n>), source (ticketing, entitlements, documents or resolutions), ref (the id in
that system), title, effective_date, authority (policy, runbook or past_resolution; None for a system record),
version (documents only), link (where a person can open the source), fetched_at (when we looked, UTC), detail (one
plain sentence) and topic (what a document or past resolution is about; None for a system record).
When a source has nothing, or cannot be read, the page gets a gap: a sentence that tells the analyst what to do by hand.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from . import lookup, rules, store

AS_OF = date(2026, 11, 1)  # the lab's fixed "today", so every run gives the same answer

LINKS = {
    "ticketing": "https://ticketing.example.test/tickets/{ref}",
    "entitlements": "https://accounts.example.test/customers/{ref}/plan",
    "documents": "https://help.example.test/articles/{ref}?version={version}",
    "resolutions": "https://ticketing.example.test/tickets/{ref}",
}
SEARCH_LINK = "https://help.example.test/search"


@dataclass
class Bundle:
    ticket: dict | None = None
    items: list[dict] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)


def _item(n: int, source: str, ref: str, title: str, effective, now: str, detail: str, authority=None, version=None, topic=None) -> dict:
    return {"id": f"ev-{source}-{n}", "source": source, "ref": ref, "title": title, "effective_date": effective.isoformat(),
            "authority": authority, "version": version, "link": LINKS[source].format(ref=ref, version=version),
            "fetched_at": now, "detail": detail, "topic": topic}


def _exports_sentence(allowance: rules.Allowance) -> str:
    if allowance.reason == "plan_not_in_force":
        return "Exports: the plan was not in force on the day the ticket was opened."
    if not allowance.allowed:
        return "Exports: not included in this plan."
    return "Exports: no limit." if allowance.limit is None else f"Exports: up to {allowance.limit} a day."


def gather(conn, ticket_id: str, now: str) -> Bundle:
    """Look the ticket up in the synced store, its customer's plan, and the matching articles. `now` is the fetch time."""
    got = Bundle()
    t = got.ticket = store.ticket(conn, ticket_id)
    if t is None:
        got.gaps.append(f"{ticket_id} is not in the synced store yet. Run the sync, or open it in the ticketing system: "
                        + LINKS["ticketing"].format(ref=ticket_id))
        return got
    opened = t["created_at"].date()
    got.items.append(_item(1, "ticketing", t["ticket_id"], t["subject"], opened, now,
                           f"Status {t['status']}, category {t['category']}, customer {t['customer_id']}."))
    ent = store.entitlement(conn, t["customer_id"])
    if ent is None:
        got.gaps.append(f"No entitlement record for {t['customer_id']}. Check the plan by hand: "
                        + LINKS["entitlements"].format(ref=t["customer_id"]))
    else:
        detail = (f"Plan {ent['plan']}, {ent['seats']} seats, {ent['support_tier']} support. "
                  + _exports_sentence(rules.export_allowance(ent, opened)))
        if rules.expiring_soon(ent, AS_OF):
            detail += f" The plan ends on {ent['valid_to'].isoformat()}."
        got.items.append(_item(1, "entitlements", ent["customer_id"], f"{ent['plan'].capitalize()} plan", ent["valid_from"], now, detail))
    for n, d in enumerate(lookup.match_documents(store.documents(conn), t["category"], t["subject"], opened), 1):
        got.items.append(_item(n, "documents", d["doc_id"], d["title"], d["effective_date"], now, d["summary"],
                               authority=d["authority"], version=d["version"], topic=d["topic"]))
    for n, r in enumerate(lookup.match_resolutions(store.resolutions(conn), t["category"], t["subject"], opened), 1):
        got.items.append(_item(n, "resolutions", r["ticket_id"], r["subject"], r["resolved_on"], now, r["summary"],
                               authority="past_resolution", topic=r["topic"]))
    if not any(i["source"] == "documents" for i in got.items):
        got.gaps.append(f"No article matches this ticket (category {t['category']}). Search the help center by hand: {SEARCH_LINK}")
    return got


def display(item: dict) -> dict[str, str]:
    """The fields the page template uses, all as text."""
    return {
        "id": item["id"], "source": item["source"], "link": item["link"], "title": item["title"],
        "ref_text": item["ref"] + (f" v{item['version']}" if item["version"] else ""),
        "effective_date": item["effective_date"], "authority": item["authority"] or "system record", "detail": item["detail"],
    }
