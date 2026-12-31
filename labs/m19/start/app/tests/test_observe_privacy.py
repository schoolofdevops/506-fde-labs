"""The privacy check (module 16): what a span or a log must never hold. Pure: the files are given as text."""
import json

from app.observe import privacy

SECRETS = {"the ticketing token": "lab-sandbox-token-not-real", "the model key": "lab-model-key-not-real"}
SUBJECTS = ["Cannot export the monthly usage report"]


def line(**attrs):
    return json.dumps({"name": "x", "attrs": attrs})


def test_clean_files_have_no_problem():
    assert privacy.scan(line(**{"fde.boundary": "api"}), {"the page's log": '{"event":"request_done"}'}, SECRETS, SUBJECTS) == []


def test_an_attribute_that_is_not_on_the_allowed_list_is_a_problem():
    problems = privacy.scan(line(**{"http.request.header.authorization": "x"}), {}, SECRETS, SUBJECTS)
    assert len(problems) == 1 and "not on the allowed list" in problems[0]


def test_a_secret_in_a_span_file_or_a_log_is_a_problem_and_the_message_does_not_repeat_it():
    problems = privacy.scan(line(), {"the page's log": "token lab-sandbox-token-not-real"}, SECRETS, SUBJECTS)
    assert problems == ["the ticketing token appears in the page's log"]
    assert not any("lab-sandbox-token" in p for p in problems)


def test_a_header_value_is_a_problem():
    assert any("Bearer" in p for p in privacy.scan(line(), {"a log": "Authorization: Bearer abc"}, SECRETS, SUBJECTS))


def test_ticket_text_in_a_span_is_a_problem():
    problems = privacy.scan(line() + "\n" + json.dumps({"name": "Cannot export the monthly usage report", "attrs": {}}), {}, SECRETS, SUBJECTS)
    assert problems == ["ticket text appears in the span file"]


def test_a_line_that_is_not_json_is_a_problem():
    assert any("not JSON" in p for p in privacy.scan("oops", {}, SECRETS, SUBJECTS))


def test_a_short_value_is_ignored_because_it_would_match_ordinary_words():
    assert privacy.scan(line(), {"a log": "abc"}, {"a key": "abc"}, ["short"]) == []
