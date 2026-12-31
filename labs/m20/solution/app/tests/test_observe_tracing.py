"""Spans (module 16): nesting, the correlation id, the trace context carried between systems, and what may be written."""
import httpx
import pytest

from app.ai.adapter import ModelClient
from app.observe import report, tracing

TRACE, PARENT = "4bf92f3577b34da6a3ce929d0e0e4736", "00f067aa0ba902b7"


@pytest.fixture
def spans_file(tmp_path):
    path = tmp_path / "traces.jsonl"
    tracing.configure(path, "test")
    yield path
    tracing.configure(None, "test")


def test_scrub_keeps_allowed_names_and_drops_everything_else():
    kept = tracing.scrub({"http.response.status_code": 200, "fde.ticket_id": "TKT-48213", "http.request.header.authorization": "x",
                          "fde.category": "Bearer abc", "fde.task": "a" * 81, "fde.ai.reason": "two\nlines", "made.up": 1, "fde.ai.calls": None})
    assert kept == {"http.response.status_code": 200, "fde.ticket_id": "TKT-48213"}


def test_spans_nest_and_every_span_carries_the_correlation_id(spans_file):
    token = tracing.bind("c-1")
    with tracing.span("outer", "api", "server"):
        with tracing.span("inner", "database", "client"):
            pass
    tracing.unbind(token)
    got = {s["name"]: s for s in report.load(spans_file)}
    assert got["inner"]["parent_id"] == got["outer"]["span_id"] and got["inner"]["trace_id"] == got["outer"]["trace_id"]
    assert got["outer"]["parent_id"] is None and got["inner"]["boundary"] == "database"
    assert {s["correlation_id"] for s in got.values()} == {"c-1"}


def test_an_exception_marks_the_span_as_an_error_and_is_raised_again(spans_file):
    with pytest.raises(ValueError):
        with tracing.span("boom", "api"):
            raise ValueError("no")
    assert report.load(spans_file)[0]["status"] == "error"


def test_with_no_provider_a_span_is_nothing_and_no_header_is_added():
    tracing.configure(None, "test")
    with tracing.span("x", "api") as s:
        assert s is None
        assert "traceparent" not in tracing.inject_headers({})


def test_an_outgoing_call_carries_a_traceparent_of_the_current_span(spans_file):
    with tracing.span("client call", "connector", "client"):
        headers = tracing.inject_headers({})
    version, trace_id, span_id, flags = headers["traceparent"].split("-")
    got = report.load(spans_file)[0]
    assert (version, trace_id, span_id) == ("00", got["trace_id"], got["span_id"]) and len(flags) == 2


def test_a_server_span_continues_the_trace_the_caller_sent(spans_file):
    with tracing.span("server", "api", "server", context=tracing.extract({"traceparent": f"00-{TRACE}-{PARENT}-01"})):
        pass
    got = report.load(spans_file)[0]
    assert got["trace_id"] == TRACE and got["parent_id"] == PARENT


def test_a_traceparent_that_is_not_valid_is_ignored_and_a_new_trace_starts(spans_file):
    with tracing.span("server", "api", "server", context=tracing.extract({"traceparent": f"00-{'0' * 32}-{PARENT}-01"})):
        pass
    got = report.load(spans_file)[0]
    assert got["trace_id"] != "0" * 32 and got["parent_id"] is None


def test_a_model_call_is_a_span_with_its_spend_and_carries_the_trace_to_the_endpoint(spans_file):
    seen = {}

    def handler(request):
        seen["traceparent"], seen["cid"] = request.headers.get("traceparent"), request.headers.get("X-Correlation-ID")
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}], "usage": {"total_tokens": 42}, "model": "recorded",
                                         "lab": {"source": "recording", "latency_ms": 7}})

    model = ModelClient("http://model.test/v1", "lab-model-key-not-real", "recorded", 5.0)
    model._http = httpx.Client(base_url="http://model.test/v1", transport=httpx.MockTransport(handler))
    token = tracing.bind("m-1")
    with tracing.span("outer", "api", "server"):
        model.complete("classify_ticket", {"ticket": {"id": "TKT-48213"}}, "m-1")
    tracing.unbind(token)
    got = {s["name"]: s for s in report.load(spans_file)}["model classify_ticket"]
    assert got["boundary"] == "model" and got["attrs"]["fde.model.cost_units"] == 42 and got["attrs"]["fde.model.source"] == "recording"
    assert seen["traceparent"].split("-")[1:3] == [got["trace_id"], got["span_id"]] and seen["cid"] == "m-1"
