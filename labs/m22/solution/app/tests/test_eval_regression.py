"""Tests for running cases, comparing two systems and the regression set (module 12). Nothing needs to be running."""
import json

import pytest

from app.ai.adapter import ModelResult
from app.evals import cases, report, runner
from app.evals.grade import Verdict
from app.evals.systems import Outcome

LINE = {"case_id": "c-005", "category": "how_to", "stratum": "rare", "ticket_id": "TKT-44026", "expected_evidence": [],
        "permitted_actions": ["route_to_person", "show_evidence_only"], "expected_decision": "escalate"}
OTHER = {**LINE, "case_id": "c-006", "category": "billing", "ticket_id": "TKT-48590", "stratum": "consequential",
         "permitted_actions": ["route_to_person"]}


def case(data):
    return cases.parse(json.dumps(data))


class Found:
    def __init__(self, ticket, items=()):
        self.ticket, self.items, self.gaps = ticket, list(items), []


class NoModel:
    def complete(self, task, payload, correlation_id=""):
        return ModelResult(None, "fallback", "none", 0, 0, "there is no recording for this input")


def thin(ticket_id, category):
    ticket = {"ticket_id": ticket_id, "subject": "How do I add a custom field", "category": category}
    items = [{"id": "ev-ticketing-1", "source": "ticketing", "ref": ticket_id, "version": None, "title": "t", "authority": None,
              "effective_date": "2026-10-01", "detail": "d", "topic": None, "link": "x", "fetched_at": "now"}]
    return Found(ticket, items)


def test_evaluate_grades_each_case_with_the_system_asked_for(monkeypatch):
    monkeypatch.setattr(runner.items, "gather", lambda conn, tid, now: thin(tid, "how_to"))
    rows = runner.evaluate(None, NoModel(), [case(LINE)], "candidate")
    assert [(r.case.case_id, r.verdict.result, r.outcome.calls) for r in rows] == [("c-005", "pass", 0)]
    rows = runner.evaluate(None, NoModel(), [case(LINE)], "baseline")
    assert [(r.verdict.result, r.outcome.calls) for r in rows] == [("abstain", 1)]


def test_a_case_whose_category_is_not_the_tickets_is_refused(monkeypatch):
    monkeypatch.setattr(runner.items, "gather", lambda conn, tid, now: thin(tid, "billing"))
    with pytest.raises(cases.CaseError, match="is in category billing, the case says how_to"):
        runner.evaluate(None, NoModel(), [case(LINE)], "candidate")


def test_a_ticket_that_is_not_synced_is_refused(monkeypatch):
    monkeypatch.setattr(runner.items, "gather", lambda conn, tid, now: Found(None))
    with pytest.raises(cases.CaseError, match="not in the synced store"):
        runner.evaluate(None, NoModel(), [case(LINE)], "candidate")


def test_promote_copies_the_labels_numbers_the_copy_and_records_where_it_came_from():
    made = runner.promote([case(LINE), case(OTHER)], [], ["c-006", "c-005"], "drafted from nothing")
    assert [(c.case_id, c.from_case, c.ticket_id, c.why) for c in made] == [("c-001", "c-006", "TKT-48590", "drafted from nothing"),
                                                                           ("c-002", "c-005", "TKT-44026", "drafted from nothing")]
    assert made[0].expected_decision == "escalate" and made[0].permitted_actions == ("route_to_person",)
    assert json.loads(made[0].to_json())["from_case"] == "c-006"


def test_promote_skips_a_case_that_is_already_there_and_refuses_an_unknown_one():
    first = runner.promote([case(LINE)], [], ["c-005"], "why")
    assert runner.promote([case(LINE)], first, ["c-005"], "why") == []
    with pytest.raises(cases.CaseError, match="no case c-099"):
        runner.promote([case(LINE)], [], ["c-099"], "why")


def test_a_regression_file_round_trips_through_save_and_load(tmp_path):
    path = runner.regression_path(tmp_path)
    assert path == tmp_path / "regression" / "v1" / "cases.jsonl" and runner.load_if_there(path) == []
    runner.save(path, runner.promote([case(LINE), case(OTHER)], [], ["c-005", "c-006"], "why"))
    assert [(c.case_id, c.from_case) for c in runner.load_if_there(path)] == [("c-001", "c-005"), ("c-002", "c-006")]
    assert runner.regression_path(tmp_path) == path


def scored(case_id, result, decision="draft"):
    c = case({**LINE, "case_id": case_id})
    return report.Scored(c, Outcome(decision, (), (), 1 if decision else 0, 0, 0), Verdict(result, "x"))


def test_compare_lists_what_got_better_what_got_worse_and_where_neither_answered():
    base = [scored("c-001", "fail"), scored("c-002", "pass"), scored("c-003", "pass"), scored("c-004", "abstain", None)]
    cand = [scored("c-001", "pass"), scored("c-002", "abstain", "escalate"), scored("c-003", "pass"), scored("c-004", "abstain", "escalate")]
    assert report.compare(base, cand) == {"better": [("c-001", "fail")], "worse": [("c-002", "abstain")], "neither": [("c-004", "")]}
