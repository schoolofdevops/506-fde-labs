"""Module 13: the rule that says whether a call to a model may leave the application. Offline, nothing started."""
from app.ai.egress import BLOCKED, decide
from app.ai.switches import Switches

ON = Switches(generation=True, external=True)
OFF = Switches(generation=True, external=False)
LOCAL = ("127.0.0.1", "localhost")
URL = "http://127.0.0.1:8613/v1"
VENDOR = "https://models.vendor.example/v1"


def test_switch_on_and_an_approved_host_goes_ahead():
    assert decide(ON, URL, LOCAL) is None


def test_switch_off_refuses_even_an_approved_host():
    why = decide(OFF, URL, LOCAL)
    assert why and why.startswith(BLOCKED) and "EXTERNAL_MODEL_CALLS" in why


def test_a_host_that_is_not_on_the_list_is_refused_and_named():
    why = decide(ON, VENDOR, LOCAL)
    assert why and why.startswith(BLOCKED) and "models.vendor.example" in why


def test_the_switch_is_asked_before_the_host():
    assert "EXTERNAL_MODEL_CALLS" in decide(OFF, VENDOR, LOCAL)


def test_capital_letters_and_spaces_in_the_list_do_not_matter():
    assert decide(ON, "http://LocalHost:8613/v1", (" LOCALHOST ",)) is None


def test_a_look_alike_host_is_not_the_same_host():
    assert decide(ON, "http://127.0.0.1.evil.example/v1", LOCAL)
    assert decide(ON, "http://localhost.evil.example/v1", LOCAL)


def test_an_address_with_no_host_is_refused():
    assert decide(ON, "not a url", LOCAL)
    assert decide(ON, "", LOCAL)


def test_the_other_switch_is_not_this_rules_business():
    assert decide(Switches(generation=False, external=True), URL, LOCAL) is None
