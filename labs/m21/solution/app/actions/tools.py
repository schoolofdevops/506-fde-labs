"""The lookups a workflow may run, offered as read tools.

A tool is narrow on purpose. Each one reads one source for one ticket and takes one argument, the ticket id. There is
no tool that takes a customer id, a search text or a query, so a caller cannot ask for more than the page already shows.

    get_ticket             the ticket as the connector stored it
    get_entitlement        the plan of the customer on that ticket
    search_articles        the help articles that match the ticket (the version in force on the day it was opened)
    find_past_resolutions  how earlier tickets of the same kind were closed

Every call goes through call(): the request is checked first (check_call), then the lookup runs. A model may only
choose among LOOKUPS, and none of these tools writes anything.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from ..evidence import items, store

TICKET_ID = re.compile(r"^TKT-\d{5}$")
ARGUMENTS = {"ticket_id": "the id of the ticket being worked on, such as TKT-48213"}


class ToolRefused(Exception):
    """The request was not one this workflow allows. Nothing was looked up."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    read: Callable  # (conn, ticket row, fetch time) -> list of evidence items


TOOLS = {t.name: t for t in (
    Tool("get_ticket", "The ticket itself: subject, status, category and customer.", lambda conn, t, now: items.from_ticket(t, now)),
    Tool("get_entitlement", "The plan of the customer on this ticket: seats, support tier and export allowance.", items.from_entitlement),
    Tool("search_articles", "The help articles that match this ticket, each with its authority and effective date.", items.from_documents),
    Tool("find_past_resolutions", "How earlier tickets of the same kind were closed. The weakest kind of source.", items.from_resolutions),
)}
LOOKUPS = ("get_entitlement", "search_articles", "find_past_resolutions")  # what a model may choose from


def check_call(name: str, arguments, working_on: str) -> None:
    """Refuse a request this workflow does not allow, before anything is looked up. Raises ToolRefused with the reason.

    `working_on` is the ticket the workflow was started for. Three rules:
    1. the tool is one of TOOLS;
    2. the arguments are exactly one field, ticket_id, written as a ticket id;
    3. that ticket is the one being worked on, not any other.
    """
    if name not in TOOLS:
        raise ToolRefused(f"{name} is not a tool this workflow has")
    if not isinstance(arguments, dict) or set(arguments) != {"ticket_id"}:
        raise ToolRefused(f"{name} takes exactly one argument, ticket_id")
    ticket_id = arguments["ticket_id"]
    if not isinstance(ticket_id, str) or not TICKET_ID.match(ticket_id):
        raise ToolRefused(f"{ticket_id} is not a ticket id")
    if ticket_id != working_on:
        raise ToolRefused(f"{name} may only look up {working_on}, the ticket being worked on, not {ticket_id}")


def call(conn, name: str, arguments: dict, working_on: str, now: str, audiences: tuple[str, ...] = ("all",)) -> list[dict]:
    """Run one read tool and return the evidence items it found (an empty list when the source has nothing)."""
    check_call(name, arguments, working_on)
    ticket = store.ticket(conn, arguments["ticket_id"])
    return [] if ticket is None else TOOLS[name].read(conn, {**ticket, "audiences": audiences}, now)


def described(names=tuple(TOOLS)) -> list[dict]:
    """The tools as a caller sees them: name, what it does, and its arguments."""
    return [{"name": n, "description": TOOLS[n].description, "arguments": dict(ARGUMENTS)} for n in names]
