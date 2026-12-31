"""Module 14 (optional section): a sanitized trace keeps named fields and nothing else. Offline, nothing started."""
import json

from app.authz import trace

LINE = {"ts": "2026-12-28T10:00:00.000000Z", "service": "app", "event": "request_done", "correlation_id": "review-0001", "method": "GET",
        "path": "/tickets/TKT-48213", "status": 200, "actor": "tomas", "tenant": "corvane", "duration_ms": 12.5}


def test_only_the_named_fields_survive():
    noisy = {**LINE, "body": "a note nobody else should read", "authorization": "Bearer x", "model_api_key": "k", "note_text": "private"}
    assert trace.sanitize(noisy) == LINE


def test_a_field_added_to_the_log_later_is_left_out_until_someone_decides():
    assert "brand_new_field" not in trace.sanitize({**LINE, "brand_new_field": 1})


def test_only_the_lines_of_one_request_are_returned_in_order():
    text = "\n".join(json.dumps(x) for x in (LINE, {**LINE, "correlation_id": "other"}, {**LINE, "event": "later"})) + "\nnot json at all\n"
    got = trace.for_request(text, "review-0001")
    assert [g["event"] for g in got] == ["request_done", "later"]


def test_a_request_with_no_lines_gives_an_empty_list():
    assert trace.for_request("", "nothing") == []
