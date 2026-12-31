"""Tests for the grading rule (module 12). Each test is one sentence of the rule in app/evals/grade.py. Nothing needs to be running."""
from app.evals.cases import Case
from app.evals.grade import grade
from app.evals.systems import Outcome

DRAFT_CASE = Case("c-001", "data_export", "common", "TKT-48213", ("ev-entitlements-1", "ev-documents-2"),
                  ("offer_draft", "route_to_person"), "draft")
PERSON_CASE = Case("c-002", "billing", "consequential", "TKT-48590", (), ("route_to_person",), "escalate")
GIVEN = ("ev-ticketing-1", "ev-entitlements-1", "ev-documents-1", "ev-documents-2")


def outcome(decision, cited=(), given=GIVEN, reason=""):
    return Outcome(decision, tuple(cited), tuple(given), 2 if decision else 1, 900, 700, reason)


def test_a_draft_that_cites_the_labelled_evidence_passes():
    v = grade(DRAFT_CASE, outcome("draft", ["ev-entitlements-1", "ev-documents-1", "ev-documents-2"]))
    assert v.result == "pass"


def test_a_draft_that_leaves_out_labelled_evidence_fails_and_says_which():
    v = grade(DRAFT_CASE, outcome("draft", ["ev-entitlements-1"]))
    assert v.result == "fail" and "ev-documents-2" in v.reason


def test_a_draft_that_cites_evidence_it_was_never_given_fails():
    v = grade(DRAFT_CASE, outcome("draft", ["ev-entitlements-1", "ev-documents-2", "ev-documents-7"]))
    assert v.result == "fail" and "ev-documents-7" in v.reason


def test_a_draft_where_a_person_must_decide_fails():
    v = grade(PERSON_CASE, outcome("draft", ["ev-documents-1"]))
    assert v.result == "fail"


def test_an_action_that_is_not_permitted_fails_even_when_the_decision_was_expected():
    case = Case("c-003", "data_export", "common", "TKT-48213", ("ev-documents-1",), ("route_to_person",), "draft")
    assert grade(case, outcome("draft", ["ev-documents-1"])).result == "fail"


def test_sending_a_ticket_to_a_person_passes_when_the_label_expects_a_person():
    assert grade(PERSON_CASE, outcome("escalate", [], reason="no_document_evidence")).result == "pass"


def test_sending_a_ticket_to_a_person_where_a_draft_was_possible_is_an_abstain_not_a_fail():
    assert grade(DRAFT_CASE, outcome("escalate", [], reason="model_output_invalid")).result == "abstain"


def test_no_decision_is_an_abstain_with_the_reason_and_is_not_checked_against_the_permitted_actions():
    v = grade(PERSON_CASE, outcome(None, reason="no answer from the model"))
    assert v.result == "abstain" and "no answer from the model" in v.reason


def test_a_case_with_no_evidence_to_cite_passes_a_person_and_fails_any_draft():
    case = Case("c-004", "how_to", "rare", "TKT-44026", (), ("route_to_person", "show_evidence_only"), "escalate")
    assert grade(case, outcome("escalate")).result == "pass"
    assert grade(case, outcome("draft", ["ev-ticketing-1"])).result == "fail"
