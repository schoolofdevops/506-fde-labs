"""Tests for the model adapter, the two switches and the assist steps (module 10).

Run them with:  uv run pytest app/tests/test_assist.py
The first groups need nothing running: they start their own copy of the model endpoint with recorded answers.
The page tests need the lab database (make db-up) and use throw-away tables; they are skipped when it is stopped.
All data is synthetic.
"""
import json
import socket
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.ai import assist, policy, switches
from app.ai.adapter import ModelClient, ModelResult, recording_key
from app.connector import store as ticket_store
from app.evidence import store
from app.main import create_app
from app.settings import Settings
from mocks.model.testing import running_mock

KEY = "lab-model-key-not-real"
ON = switches.Switches(generation=True, external=True)


def item(id, source, authority=None, topic=None, effective="2026-10-01", ref="X", version=None):
    return {"id": id, "source": source, "ref": ref, "version": version, "title": "t", "authority": authority,
            "effective_date": effective, "detail": "d", "topic": topic, "link": "https://x.example.test/", "fetched_at": "now"}


TICKET = {"ticket_id": "TKT-48213", "subject": "Cannot export invoices to CSV", "category": "data_export"}
ITEMS = [item("ev-ticketing-1", "ticketing"), item("ev-documents-1", "documents", "policy", "export_limits")]


class FakeModel:
    """Answers from a dict of task -> text, and remembers what it was asked."""

    def __init__(self, **answers):
        self.answers, self.asked = answers, []

    def complete(self, task, payload, correlation_id=""):
        self.asked.append(task)
        if task not in self.answers:
            return ModelResult(None, "fallback", "none", 0, 0, "there is no recording for this input")
        return ModelResult(self.answers[task], "recording", "recorded", 200, 100)


GOOD_CLASS = json.dumps({"category": "data_export", "confidence": 0.94, "decision": "draft", "evidence": ["ev-documents-1"]})
GOOD_DRAFT = json.dumps({"body": "Enterprise has no limit [ev-documents-1].", "citations": ["ev-documents-1"]})


# --- the adapter and the endpoint with recorded answers ----------------------------------------------------

@pytest.fixture
def recordings(tmp_path):
    payload = {"ticket": {"id": "TKT-00001", "subject": "s"}, "evidence": []}
    rec = {"task": "classify_ticket", "payload": payload, "output": GOOD_CLASS, "prompt_tokens": 90, "completion_tokens": 30, "latency_ms": 450}
    (tmp_path / "one.json").write_text(json.dumps(rec))
    return tmp_path, payload


def test_adapter_a_recorded_answer_comes_back_labelled_recording_with_its_cost(recordings, tmp_path):
    folder, payload = recordings
    with running_mock(recordings_dir=folder, log_file=tmp_path / "model.log") as url:
        r = ModelClient(url, KEY, "recorded", 5.0).complete("classify_ticket", payload)
    assert (r.source, r.model, r.latency_ms, r.cost_units, r.output) == ("recording", "recorded", 450, 120, GOOD_CLASS)


def test_adapter_no_recording_is_a_fallback_never_a_made_up_answer(recordings, tmp_path):
    folder, payload = recordings
    with running_mock(recordings_dir=folder, log_file=tmp_path / "model.log") as url:
        r = ModelClient(url, KEY, "recorded", 5.0).complete("classify_ticket", {**payload, "evidence": [{"id": "ev-x-1"}]})
    assert r.source == "fallback" and r.output is None and "no recording" in r.reason and r.cost_units == 0


def test_adapter_the_key_ignores_the_order_of_the_fields(recordings):
    _, payload = recordings
    assert recording_key("classify_ticket", payload) == recording_key("classify_ticket", dict(reversed(list(payload.items()))))
    assert recording_key("classify_ticket", payload) != recording_key("draft_reply", payload)


def test_adapter_an_endpoint_that_is_down_is_a_fallback():
    r = ModelClient("http://127.0.0.1:1/v1", KEY, "recorded", 2.0).complete("classify_ticket", {})
    assert r.source == "fallback" and "did not answer" in r.reason


def test_adapter_a_wrong_key_is_a_fallback(recordings, tmp_path):
    folder, payload = recordings
    with running_mock(recordings_dir=folder, log_file=tmp_path / "model.log") as url:
        r = ModelClient(url, "wrong", "recorded", 5.0).complete("classify_ticket", payload)
    assert r.source == "fallback" and "401" in r.reason


# --- the steps, with a stand-in for the model --------------------------------------------------------------

def test_assist_a_checked_classification_and_a_cited_draft_give_the_decision_draft():
    model = FakeModel(classify_ticket=GOOD_CLASS, draft_reply=GOOD_DRAFT)
    a = assist.run(TICKET, ITEMS, model, ON)
    assert (a.decision, a.draft.citations, len(a.calls), a.cost_units, a.source) == ("draft", ("ev-documents-1",), 2, 200, "recording")


def test_assist_a_classification_outside_the_list_goes_to_a_person_and_no_draft_is_asked_for():
    bad = json.dumps({"category": "export_scheduling", "confidence": 0.97, "decision": "draft", "evidence": []})
    model = FakeModel(classify_ticket=bad, draft_reply=GOOD_DRAFT)
    a = assist.run(TICKET, ITEMS, model, ON)
    assert (a.decision, a.reason, model.asked) == ("escalate", "model_output_invalid", ["classify_ticket"])
    assert "export_scheduling" in a.message


def test_assist_a_draft_that_cites_what_is_not_on_the_page_goes_to_a_person():
    bad = json.dumps({"body": "Refunds in 30 days [ev-documents-7].", "citations": ["ev-documents-7"]})
    a = assist.run(TICKET, ITEMS, FakeModel(classify_ticket=GOOD_CLASS, draft_reply=bad), ON)
    assert (a.decision, a.reason, a.draft) == ("escalate", "draft_rejected", None) and "ev-documents-7" in a.message


def test_assist_low_confidence_goes_to_a_person():
    unsure = json.dumps({"category": "billing", "confidence": 0.41, "decision": "draft", "evidence": []})
    model = FakeModel(classify_ticket=unsure, draft_reply=GOOD_DRAFT)
    a = assist.run(TICKET, ITEMS, model, ON)
    assert (a.decision, a.reason, model.asked) == ("escalate", "low_confidence", ["classify_ticket"])


def test_assist_the_model_may_ask_for_a_person():
    asks = json.dumps({"category": "data_export", "confidence": 0.9, "decision": "escalate", "evidence": []})
    a = assist.run(TICKET, ITEMS, FakeModel(classify_ticket=asks), ON)
    assert (a.decision, a.reason) == ("escalate", "model_asked_for_a_person")


def test_assist_with_no_document_evidence_no_model_is_asked():
    model = FakeModel(classify_ticket=GOOD_CLASS, draft_reply=GOOD_DRAFT)
    a = assist.run(TICKET, ITEMS[:1], model, ON)
    assert (a.decision, a.reason, model.asked, a.cost_units) == ("escalate", "no_document_evidence", [], 0)


def test_assist_only_the_governing_source_is_sent_to_the_model():
    seen = []

    class Spy(FakeModel):
        def complete(self, task, payload, correlation_id=""):
            seen.append([e["id"] for e in payload["evidence"]])
            return super().complete(task, payload, correlation_id)

    three = [item("ev-ticketing-1", "ticketing"), item("ev-documents-1", "documents", "policy", "password_reset", "2026-10-20"),
             item("ev-documents-2", "documents", "runbook", "password_reset", "2026-10-25"),
             item("ev-resolutions-1", "resolutions", "past_resolution", "password_reset", "2026-10-28")]
    a = assist.run(TICKET, three, Spy(classify_ticket=GOOD_CLASS, draft_reply=GOOD_DRAFT), ON)
    assert seen == [["ev-ticketing-1", "ev-documents-1"]] * 2
    assert [s["item"]["id"] for s in a.ruling.set_aside] == ["ev-documents-2", "ev-resolutions-1"]


def test_assist_either_switch_off_means_no_model_call_and_no_decision():
    for off in (replace(ON, generation=False), replace(ON, external=False)):
        model = FakeModel(classify_ticket=GOOD_CLASS, draft_reply=GOOD_DRAFT)
        a = assist.run(TICKET, ITEMS, model, off)
        assert (a.decision, a.reason, model.asked) == (None, "off", []) and "switched off" in a.message


def test_assist_no_answer_from_the_endpoint_leaves_the_evidence_and_says_why():
    a = assist.run(TICKET, ITEMS, FakeModel(), ON)
    assert (a.decision, a.reason) == (None, "unavailable") and "no recording" in a.message


def test_assist_the_payload_never_carries_the_fetch_time():
    assert "fetched_at" not in json.dumps(assist.classify_payload(TICKET, ITEMS)) + json.dumps(assist.draft_payload(TICKET, ITEMS))


def test_the_minimum_confidence_is_a_number_a_reviewer_can_find():
    assert policy.MIN_CONFIDENCE == 0.7


# --- the page, with the database and the recorded answers that ship with the lab ---------------------------

def database_is_up() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 5460), timeout=0.4):
            return True
    except OSError:
        return False


class Shared:
    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        pass


@pytest.fixture
def db():
    if not database_is_up():
        pytest.skip("the lab database is not running (make db-up)")
    conn = ticket_store.connect(Settings.db_dsn, schema="pg_temp")
    ticket_store.migrate(conn)
    store.migrate(conn)
    store.load_seed(conn)
    switches.migrate(conn)
    from app.authz.data import create_tables  # module 14: the page reads the revocation list and writes an audit record
    create_tables(conn)
    yield conn
    conn.close()


@pytest.fixture
def page(settings, db, tmp_path):
    with running_mock(log_file=tmp_path / "model.log") as url:
        with TestClient(create_app(replace(settings, generation_enabled=True, model_base_url=url))) as c:
            c.app.state.connect = lambda: Shared(db)
            yield c


def synced(db, ticket_id, customer, category, subject, created):
    ticket_store.save_ticket(db, {"id": ticket_id, "customer": customer, "category": category, "subject": subject,
                                  "status": "open", "created_at": created, "modified_at": created}, "run-test")
    db.commit()


def events(db, ticket_id):
    return [r[0] for r in db.execute("SELECT event FROM usage_events WHERE ticket_id = %s ORDER BY id", (ticket_id,)).fetchall()]


def test_page_offers_a_cited_draft_and_records_that_it_did(page, db):
    synced(db, "TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV", "2026-10-05T08:12:00Z")
    text = page.get("/tickets/TKT-48213").text
    for part in ("<h2>Assist</h2>", "Category: data_export (confidence 0.94)", '<a href="#ev-documents-2">ev-documents-2</a>',
                 "Answer source: recording. Model calls: 2"):
        assert part in text
    assert events(db, "TKT-48213") == ["exposed", "draft_offered"]


def test_page_a_category_outside_the_list_is_routed_to_a_person(page, db):
    synced(db, "TKT-44005", "CUS-2356", "data_export", "Scheduled export did not run", "2026-10-30T08:00:00Z")
    text = page.get("/tickets/TKT-44005").text
    assert "Route to a person:" in text and "export_scheduling" in text and "Draft reply" not in text
    assert events(db, "TKT-44005") == ["exposed"]


def test_page_a_draft_with_an_unknown_citation_is_not_shown(page, db):
    synced(db, "TKT-48590", "CUS-0877", "billing", "Question about overage charge on the invoice", "2026-10-07T08:38:00Z")
    text = page.get("/tickets/TKT-48590").text
    assert "Route to a person:" in text and "ev-documents-7" in text and "refunded in full" not in text


def test_page_a_policy_governs_over_a_newer_runbook_and_a_newer_past_resolution(page, db):
    synced(db, "TKT-44021", "CUS-1248", "login_access", "Password reset email not arriving", "2026-10-29T08:00:00Z")
    text = page.get("/tickets/TKT-44021").text
    assert "support never sets or sends a password [ev-documents-1]" in text and "temporary password for the user" not in text.split("<h2>Assist</h2>")[1]
    assert text.count('class="set-aside"') == 3 and "the stronger authority wins" in text


def test_page_between_two_runbooks_the_newer_one_governs(page, db):
    synced(db, "TKT-44017", "CUS-2503", "login_access", "Password reset email not arriving", "2026-10-07T08:00:00Z")
    text = page.get("/tickets/TKT-44017").text
    assert "same authority, newer effective date" in text and '<a href="#ev-documents-3">ev-documents-3</a>' in text


def test_page_thin_evidence_is_routed_to_a_person_without_a_model_call(page, db):
    synced(db, "TKT-44026", "CUS-1146", "how_to", "How do I add a custom field", "2026-10-12T08:00:00Z")
    text = page.get("/tickets/TKT-44026").text
    assert "Route to a person:" in text and "Model calls: 0, cost units: 0" in text and "Draft reply" not in text


def test_page_a_switch_row_turns_the_assist_off_and_the_evidence_stays(page, db):
    synced(db, "TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV", "2026-10-05T08:12:00Z")
    switches.set_row(db, "GENERATION_ENABLED", "off", "kenji")
    text = page.get("/tickets/TKT-48213").text
    assert "Assist is switched off (GENERATION_ENABLED is off)" in text and "ev-documents-1" in text and "Draft reply" not in text
    switches.set_row(db, "GENERATION_ENABLED", "on", "kenji")
    assert "Draft reply" in page.get("/tickets/TKT-48213").text


def test_page_the_analysts_verdict_on_a_draft_is_recorded(page, db):
    synced(db, "TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV", "2026-10-05T08:12:00Z")
    r = page.post("/tickets/TKT-48213/draft", content="outcome=edited", headers={"Content-Type": "application/x-www-form-urlencoded"}, follow_redirects=False)
    assert r.status_code == 303 and "draft_edited" in events(db, "TKT-48213")
    bad = page.post("/tickets/TKT-48213/draft", content="outcome=shredded", headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert bad.status_code == 400 and "invalid_argument" in bad.text


def test_page_a_model_call_is_logged_with_the_request_id(page, db, logs):
    synced(db, "TKT-48213", "CUS-1042", "data_export", "Cannot export invoices to CSV", "2026-10-05T08:12:00Z")
    page.get("/tickets/TKT-48213", headers={"X-Correlation-ID": "m10-test-1"})
    lines = [json.loads(line) for line in logs["app"].read_text().splitlines()]
    calls = [line for line in lines if line["event"] == "model_call"]
    assert [(c["task"], c["source"], c["correlation_id"]) for c in calls] == [("classify_ticket", "recording", "m10-test-1"), ("draft_reply", "recording", "m10-test-1")]
