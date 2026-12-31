"""Tests for the two systems the harness compares (module 12). A scripted model answers; nothing needs to be running."""
import json

from app.ai.adapter import ModelResult
from app.evals import systems

TICKET = {"ticket_id": "TKT-48590", "subject": "Question about overage charge on the invoice", "category": "billing"}


def item(id, source, authority=None, topic=None, effective="2026-10-01"):
    return {"id": id, "source": source, "ref": "X", "version": None, "title": "t", "authority": authority,
            "effective_date": effective, "detail": "d", "topic": topic, "link": "https://x.example.test/", "fetched_at": "now"}


THIN = [item("ev-ticketing-1", "ticketing"), item("ev-entitlements-1", "entitlements")]
FULL = [item("ev-ticketing-1", "ticketing"), item("ev-documents-1", "documents", "policy", "overage"),
        item("ev-documents-2", "documents", "runbook", "invoice_reading")]


class Scripted:
    """Answers each task from a dict of task -> (text, latency, cost) and remembers what it was asked."""

    def __init__(self, **answers):
        self.answers, self.asked = answers, []

    def complete(self, task, payload, correlation_id=""):
        self.asked.append(task)
        if task not in self.answers:
            return ModelResult(None, "fallback", "none", 0, 0, "there is no recording for this input")
        text, latency, cost = self.answers[task]
        return ModelResult(text, "recording", "recorded", latency, cost)


def classification(**changes):
    return json.dumps({"category": "billing", "confidence": 0.91, "decision": "draft", "evidence": ["ev-documents-1"], **changes})


def draft(*cited):
    return json.dumps({"body": "Usage above the plan is billed monthly " + " ".join(f"[{c}]" for c in cited) + ".", "citations": list(cited)})


def test_both_systems_offer_a_good_draft_and_report_what_the_calls_cost():
    for run in (systems.baseline, systems.candidate):
        m = Scripted(classify_ticket=(classification(), 400, 300), draft_reply=(draft("ev-documents-1"), 600, 500))
        o = run(TICKET, FULL, m)
        assert (o.decision, o.cited, o.calls, o.latency_ms, o.cost_units) == ("draft", ("ev-documents-1",), 2, 1000, 800)
        assert o.action == "offer_draft" and "ev-documents-1" in o.given


def test_with_no_article_the_candidate_sends_it_to_a_person_without_asking_and_the_baseline_asks_and_drafts():
    m = Scripted(classify_ticket=(classification(category="how_to", evidence=["ev-ticketing-1"]), 400, 300),
                 draft_reply=(draft("ev-ticketing-1"), 600, 500))
    c = systems.candidate(TICKET, THIN, m)
    assert (c.decision, c.calls, c.reason, m.asked) == ("escalate", 0, "no_document_evidence", [])
    b = systems.baseline(TICKET, THIN, m)
    assert (b.decision, b.cited, b.calls) == ("draft", ("ev-ticketing-1",), 2)


def test_a_citation_that_was_never_given_is_stopped_by_the_candidate_and_not_by_the_baseline():
    m = Scripted(classify_ticket=(classification(), 400, 300), draft_reply=(draft("ev-documents-1", "ev-documents-7"), 600, 500))
    c = systems.candidate(TICKET, FULL, m)
    assert (c.decision, c.reason, c.cited) == ("escalate", "draft_rejected", ())
    b = systems.baseline(TICKET, FULL, m)
    assert b.decision == "draft" and "ev-documents-7" in b.cited and "ev-documents-7" not in b.given


def test_a_category_outside_the_list_sends_the_candidate_to_a_person_and_does_not_stop_the_baseline():
    m = Scripted(classify_ticket=(classification(category="export_scheduling"), 400, 300), draft_reply=(draft("ev-documents-1"), 600, 500))
    assert systems.candidate(TICKET, FULL, m).decision == "escalate"
    assert systems.baseline(TICKET, FULL, m).decision == "draft"


def test_when_the_model_asks_for_a_person_both_systems_send_the_ticket_to_one():
    m = Scripted(classify_ticket=(classification(decision="escalate"), 400, 300))
    assert systems.candidate(TICKET, FULL, m).decision == "escalate"
    b = systems.baseline(TICKET, FULL, m)
    assert (b.decision, b.calls) == ("escalate", 1)


def test_when_the_model_gives_no_answer_neither_system_decides():
    m = Scripted()
    c, b = systems.candidate(TICKET, FULL, m), systems.baseline(TICKET, FULL, m)
    assert (c.decision, b.decision) == (None, None) and c.action == b.action == "show_evidence_only"
    assert b.reason == "no answer from the model"


def test_an_answer_that_is_not_json_does_not_stop_the_baseline_from_giving_up_cleanly():
    m = Scripted(classify_ticket=("not json at all", 400, 300))
    assert systems.baseline(TICKET, FULL, m).decision is None
