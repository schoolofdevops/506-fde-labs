"""Tests for the read tools and for the loop that lets a model choose the next lookup (module 11).

Run them with:  uv run pytest app/tests/test_tools.py
Most need nothing running. The last one needs the lab database (make db-up) and is skipped when it is stopped.
All data is synthetic.
"""
import json
import socket

import pytest

from app.actions import lookup, tools
from app.ai.adapter import ModelResult
from app.connector import store as ticket_store
from app.evidence import items, store
from app.settings import Settings

from .conftest import temp_db

TICKET = {"ticket_id": "TKT-48213", "customer_id": "CUS-1042", "category": "data_export", "subject": "Cannot export invoices to CSV"}
MINE = {"ticket_id": "TKT-48213"}


def refused(name, arguments, working_on="TKT-48213") -> str:
    with pytest.raises(tools.ToolRefused) as e:
        tools.check_call(name, arguments, working_on)
    return str(e.value)


# --- the check on one request ------------------------------------------------------------------------------

def test_check_a_lookup_for_the_ticket_being_worked_on_is_allowed():
    for name in tools.TOOLS:
        assert tools.check_call(name, MINE, "TKT-48213") is None


def test_check_a_tool_that_does_not_exist_is_refused():
    assert "close_ticket is not a tool" in refused("close_ticket", MINE)


def test_check_an_extra_argument_is_refused():
    assert "exactly one argument" in refused("get_entitlement", {"ticket_id": "TKT-48213", "customer_id": "CUS-0877"})


def test_check_a_missing_argument_is_refused():
    assert "exactly one argument" in refused("search_articles", {})


def test_check_arguments_that_are_not_an_object_are_refused():
    assert "exactly one argument" in refused("search_articles", "TKT-48213")


def test_check_a_value_that_is_not_a_ticket_id_is_refused():
    assert "not a ticket id" in refused("get_ticket", {"ticket_id": "TKT-48213 OR 1=1"})


def test_check_another_ticket_is_refused_and_the_reason_names_both():
    reason = refused("get_entitlement", {"ticket_id": "TKT-48590"})
    assert "TKT-48213" in reason and "TKT-48590" in reason


# --- the tools and the loop, with stand-ins for the sources and the model ----------------------------------

@pytest.fixture
def looked(monkeypatch):
    """Replace the four sources. Returns the list of (tool, ticket id) that were really looked up."""
    seen = []

    def reader(name):
        def read(conn, ticket, now):
            seen.append((name, ticket["ticket_id"]))
            return [{"id": f"ev-{name}-1", "source": name, "ref": ticket["ticket_id"], "version": None, "title": "t",
                     "authority": None, "effective_date": "2026-10-01", "detail": "d", "topic": None, "fetched_at": now}]
        return read

    monkeypatch.setattr(tools.store, "ticket", lambda conn, ticket_id: {**TICKET, "ticket_id": ticket_id})
    monkeypatch.setattr(tools, "TOOLS", {n: tools.Tool(n, "d", reader(n)) for n in tools.TOOLS})
    return seen


class FakeModel:
    """Names one tool per call, from a list, then says done. Remembers the payloads it was shown."""

    def __init__(self, *answers):
        self.answers, self.shown = list(answers), []

    def complete(self, task, payload, correlation_id=""):
        self.shown.append(payload)
        if not self.answers:
            return ModelResult(json.dumps({"tool": "done", "arguments": {}}), "recording", "recorded", 200, 100)
        answer = self.answers.pop(0)
        if answer is None:
            return ModelResult(None, "fallback", "none", 0, 0, "there is no recording for this input")
        text = answer if isinstance(answer, str) else json.dumps({"tool": answer[0], "arguments": {"ticket_id": answer[1]}})
        return ModelResult(text, "recording", "recorded", 200, 100)


def test_call_a_refused_request_looks_nothing_up(looked):
    with pytest.raises(tools.ToolRefused):
        tools.call(None, "get_entitlement", {"ticket_id": "TKT-48590"}, "TKT-48213", "now")
    assert looked == []


def test_fixed_runs_every_lookup_in_the_same_order_and_asks_no_model(looked):
    path = lookup.fixed(None, TICKET, "now")
    assert [s.tool for s in path.steps] == list(tools.LOOKUPS) and path.calls == [] and path.cost_units == 0


def test_chosen_runs_what_the_model_names_and_stops_when_it_says_done(looked):
    model = FakeModel(("search_articles", "TKT-48213"), ("get_entitlement", "TKT-48213"))
    path = lookup.chosen(None, TICKET, model, "now")
    assert looked == [("search_articles", "TKT-48213"), ("get_entitlement", "TKT-48213")]
    assert (path.lookups, len(path.calls), path.cost_units, path.ended) == (2, 3, 300, "the model said it had enough")


def test_chosen_shows_the_model_what_earlier_lookups_found(looked):
    model = FakeModel(("search_articles", "TKT-48213"))
    lookup.chosen(None, TICKET, model, "now")
    assert model.shown[0]["seen"] == [] and model.shown[1]["seen"][0]["found"][0]["id"] == "ev-search_articles-1"
    assert "fetched_at" not in json.dumps(model.shown) and "status" not in json.dumps(model.shown).lower()


def test_chosen_a_request_for_another_ticket_ends_the_run_with_nothing_from_that_ticket(looked):
    model = FakeModel(("get_entitlement", "TKT-48590"), ("search_articles", "TKT-48213"))
    path = lookup.chosen(None, TICKET, model, "now")
    assert looked == [] and path.items == [] and path.refused and path.ended == "a request was refused"
    assert len(path.calls) == 1  # the model is not asked again after a refusal


def test_chosen_stops_at_the_limit_whatever_the_model_wants(looked):
    model = FakeModel(*[(name, "TKT-48213") for name in tools.TOOLS], ("get_ticket", "TKT-48213"))
    path = lookup.chosen(None, TICKET, model, "now")
    assert path.lookups == lookup.MAX_STEPS == 4 and "limit" in path.ended and len(path.calls) == 4


def test_chosen_the_same_lookup_twice_ends_the_run(looked):
    model = FakeModel(("search_articles", "TKT-48213"), ("search_articles", "TKT-48213"))
    path = lookup.chosen(None, TICKET, model, "now")
    assert path.lookups == 1 and "second time" in path.ended


def test_chosen_an_answer_that_cannot_be_read_ends_the_run(looked):
    path = lookup.chosen(None, TICKET, FakeModel("I would start with the articles."), "now")
    assert path.lookups == 0 and "could not be read" in path.ended


def test_chosen_no_model_answer_ends_the_run_and_says_why(looked):
    path = lookup.chosen(None, TICKET, FakeModel(None), "now")
    assert path.lookups == 0 and "no recording" in path.ended


def test_every_tool_takes_the_ticket_id_and_nothing_else():
    assert all(set(t["arguments"]) == {"ticket_id"} for t in tools.described())
    assert set(tools.LOOKUPS) < set(tools.TOOLS)


# --- with the lab database ---------------------------------------------------------------------------------

def database_is_up() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 5460), timeout=0.4):
            return True
    except OSError:
        return False


def test_the_tools_return_exactly_what_the_page_shows():
    if not database_is_up():
        pytest.skip("the lab database is not running (make db-up)")
    conn = temp_db()
    ticket_store.migrate(conn)
    store.migrate(conn)
    store.load_seed(conn)
    ticket_store.save_ticket(conn, {"id": "TKT-44021", "customer": "CUS-1042", "category": "login_access", "subject": "Password reset email not arriving",
                                    "status": "open", "created_at": "2026-10-29T08:00:00Z", "modified_at": "2026-10-29T08:00:00Z"}, "run-test")
    page = items.gather(conn, "TKT-44021", "now").items
    by_tool = [i for name in tools.TOOLS for i in tools.call(conn, name, {"ticket_id": "TKT-44021"}, "TKT-44021", "now")]
    conn.close()
    assert by_tool == page and len(page) == 7
