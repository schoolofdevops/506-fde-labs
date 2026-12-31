"""Module 13: the model client asks before it calls. Offline: a fake endpoint counts the requests that reach it."""
from pathlib import Path

import httpx

from app.ai.adapter import ModelClient
from app.ai.egress import BLOCKED, Egress
from app.ai.switches import Switches
from app.settings import Settings

URL = "http://127.0.0.1:8613/v1"
ANSWER = {"model": "recorded", "choices": [{"message": {"content": "{}"}}], "usage": {"total_tokens": 3},
          "lab": {"source": "recording", "latency_ms": 5}}


class Counting:
    """A stand-in for the model endpoint that counts what reaches it."""

    def __init__(self):
        self.requests = 0
        self.transport = httpx.MockTransport(self.answer)

    def answer(self, request):
        self.requests += 1
        return httpx.Response(200, json=ANSWER)


class Refuses:
    def __init__(self, why="blocked: for the test"):
        self.why, self.asked = why, 0

    def refusal(self, base_url):
        self.asked += 1
        return self.why


class Allows:
    def refusal(self, base_url):
        return None


def client(egress, endpoint):
    c = ModelClient(URL, "k", "recorded", 5.0, egress=egress)
    c._http = httpx.Client(base_url=URL, transport=endpoint.transport)
    return c


def cfg():
    return Settings(ticketing_base_url="http://x", ticketing_api_token="t", log_file=Path("x.log"))


def boom():
    raise ConnectionError("the database is down")


def test_a_refusal_means_no_request_reaches_the_endpoint():
    endpoint = Counting()
    result = client(Refuses(), endpoint).complete("classify_ticket", {})
    assert endpoint.requests == 0 and result.source == "fallback"


def test_an_allowed_call_is_still_made():
    endpoint = Counting()
    result = client(Allows(), endpoint).complete("classify_ticket", {})
    assert endpoint.requests == 1 and result.source == "recording"


def test_the_reason_travels_in_the_result():
    result = client(Refuses("blocked: switched off"), Counting()).complete("classify_ticket", {})
    assert result.source == "fallback" and result.reason == "blocked: switched off"


def test_the_client_asks_before_every_call_not_once():
    egress = Refuses()
    c = client(egress, Counting())
    c.complete("classify_ticket", {})
    c.complete("draft_reply", {})
    assert egress.asked == 2


def test_when_the_switches_cannot_be_read_no_call_is_made():
    endpoint = Counting()
    result = client(Egress(cfg(), read_switches=boom), endpoint).complete("classify_ticket", {})
    assert endpoint.requests == 0 and result.reason.startswith(BLOCKED) and "ConnectionError" in result.reason


def test_a_switch_that_is_off_stops_the_call_through_the_real_guard():
    endpoint = Counting()
    guard = Egress(cfg(), read_switches=lambda: Switches(generation=True, external=False))
    result = client(guard, endpoint).complete("classify_ticket", {})
    assert endpoint.requests == 0 and "EXTERNAL_MODEL_CALLS" in result.reason
