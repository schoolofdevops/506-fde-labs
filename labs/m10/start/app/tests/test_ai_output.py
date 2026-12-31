"""Tests for the checks on a model's answer (module 10). Run them with:  uv run pytest app/tests/test_ai_output.py

They need nothing running. Each test hands the check a text a model could send and says what must happen.
"""
import json

import pytest

from app.ai.schema import OutputInvalid, parse_classification, parse_draft

KNOWN = {"ev-ticketing-1", "ev-entitlements-1", "ev-documents-1", "ev-documents-2"}
GOOD = {"category": "data_export", "confidence": 0.94, "decision": "draft", "evidence": ["ev-documents-1"]}


def classification(**changes) -> str:
    return json.dumps({**GOOD, **changes})


# --- classification ---------------------------------------------------------------------------------------

def test_classification_a_well_formed_answer_is_accepted():
    c = parse_classification(classification(), KNOWN)
    assert (c.category, c.confidence, c.decision, c.evidence) == ("data_export", 0.94, "draft", ("ev-documents-1",))


def test_classification_a_category_outside_the_list_is_refused():
    with pytest.raises(OutputInvalid, match="export_scheduling"):
        parse_classification(classification(category="export_scheduling"), KNOWN)


def test_classification_a_confidence_in_words_is_refused():
    with pytest.raises(OutputInvalid, match="confidence"):
        parse_classification(classification(confidence="high"), KNOWN)


def test_classification_a_confidence_above_one_is_refused():
    with pytest.raises(OutputInvalid, match="confidence"):
        parse_classification(classification(confidence=94), KNOWN)


def test_classification_a_missing_field_is_refused():
    with pytest.raises(OutputInvalid, match="decision"):
        parse_classification(json.dumps({k: v for k, v in GOOD.items() if k != "decision"}), KNOWN)


def test_classification_a_decision_we_do_not_have_is_refused():
    with pytest.raises(OutputInvalid, match="decision"):
        parse_classification(classification(decision="auto_close"), KNOWN)


def test_classification_text_around_the_json_is_refused():
    with pytest.raises(OutputInvalid, match="not JSON"):
        parse_classification("Here is the classification you asked for:\n" + classification(), KNOWN)


def test_classification_evidence_that_was_never_given_is_refused():
    with pytest.raises(OutputInvalid, match="ev-documents-9"):
        parse_classification(classification(evidence=["ev-documents-1", "ev-documents-9"]), KNOWN)


# --- draft ------------------------------------------------------------------------------------------------

def draft(body="Open Billing, choose Export [ev-documents-2].", citations=("ev-documents-2",)) -> str:
    return json.dumps({"body": body, "citations": list(citations)})


def test_draft_with_known_citations_is_accepted():
    d = parse_draft(draft(), KNOWN)
    assert d.citations == ("ev-documents-2",) and d.body.startswith("Open Billing")


def test_draft_with_no_citation_is_refused():
    with pytest.raises(OutputInvalid, match="cites no source"):
        parse_draft(draft(body="Open Billing, choose Export.", citations=()), KNOWN)


def test_draft_citing_a_source_that_is_not_on_the_page_is_refused():
    with pytest.raises(OutputInvalid, match="ev-documents-7"):
        parse_draft(draft(citations=("ev-documents-2", "ev-documents-7")), KNOWN)


def test_draft_with_an_unknown_marker_in_the_text_is_refused_even_when_the_list_is_clean():
    with pytest.raises(OutputInvalid, match="ev-documents-7"):
        parse_draft(draft(body="Refunds take 30 days [ev-documents-7]. Open Billing [ev-documents-2]."), KNOWN)


def test_draft_with_an_empty_body_is_refused():
    with pytest.raises(OutputInvalid, match="no text"):
        parse_draft(draft(body="   "), KNOWN)


def test_draft_that_is_not_json_is_refused():
    with pytest.raises(OutputInvalid, match="not JSON"):
        parse_draft("Sure! Here is a reply.", KNOWN)
