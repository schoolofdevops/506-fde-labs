"""Profiles and the inventory (module 22). Pure: no database and no service; the connector's own files are read as text.

The first profile is read out of the connector written for Corvane, so a change to a constant there shows up here.
"""
import tomllib
from pathlib import Path

from app.reuse import inventory, profile

TEMPLATE = Path(profile.__file__).with_name("carrier.template.toml")
CARRIER = {
    "name": "carrier",
    "request": {"list_path": "/events", "items_key": "items", "next_key": "next_cursor", "cursor_param": "cursor", "limit_param": "limit",
                "since_param": "", "auth": "none", "page_size": 25, "base_url_env": "CARRIER_BASE_URL",
                "base_url_default": "http://127.0.0.1:8611", "token_env": ""},
    "retry": {"max_retries": 3, "backoff_seconds": 0.5, "wait_cap_seconds": 10.0},
    "record": {"id_field": "event_id", "id_pattern": r"^EVT-\d{5}$", "title_field": "order_id", "status_field": "status", "time_field": "ts",
               "created_field": "", "time_format": "iso_offset", "kind_field": "hub", "account_field": "",
               "required": ["event_id", "order_id", "status", "hub", "ts"], "compare": ["order_id", "status", "hub", "ts"],
               "statuses": ["picked_up", "in_transit", "delivered"]},
}


def starter() -> dict:
    return tomllib.loads(TEMPLATE.read_text(encoding="utf-8"))


def test_there_are_26_settings_in_three_groups():
    assert len(profile.SETTINGS) == 26 and {g for g, _, _ in profile.SETTINGS} == {"request", "retry", "record"}


def test_the_starter_for_the_second_source_has_16_blank_settings_and_says_so():
    d = starter()
    assert len(profile.problems(d)) == 16 and profile.summary(d) == "16 blank settings"
    assert all(c.startswith("blank") for _, c in profile.problems(d))


def test_a_filled_in_profile_has_no_problem_and_may_leave_four_settings_blank():
    assert profile.problems(CARRIER) == []
    blank = [n for g, n, _ in profile.SETTINGS if CARRIER[g][n] == ""]
    assert blank == ["since_param", "token_env", "created_field", "account_field"]


def test_a_wrong_value_is_named_and_a_blank_is_not_called_wrong():
    d = {**CARRIER, "request": {**CARRIER["request"], "auth": "token"}, "record": {**CARRIER["record"], "id_pattern": "(", "status_field": ""}}
    found = dict(profile.problems(d))
    assert found["auth"].startswith("wrong") and found["id_pattern"].startswith("wrong") and found["status_field"].startswith("blank")
    assert profile.summary(d) == "1 blank setting and 2 settings to fix"


def test_the_required_fields_must_include_the_id_the_status_and_the_time():
    d = {**CARRIER, "record": {**CARRIER["record"], "required": ["event_id", "status"]}}
    assert dict(profile.problems(d))["required"] == "wrong: it must include ts"


def test_the_corvane_profile_is_read_out_of_the_connector():
    p = profile.from_code()
    assert (p.list_path, p.since_param, p.limit_param, p.cursor_param, p.items_key, p.next_key) == ("/tickets", "modified_since", "limit", "cursor", "items", "next_cursor")
    assert p.id_pattern == r"^TKT-\d{5}$" and p.page_size == 25 and p.max_retries == 3 and p.wait_cap_seconds == 10.0
    assert set(p.statuses) == {"new", "open", "pending_customer", "resolved", "closed"} and p.required[0] == "id"


def test_a_profile_written_as_toml_reads_back_the_same():
    p = profile.from_code()
    assert profile.from_dict(tomllib.loads(profile.render(p, "a comment"))) == p


def test_the_inventory_counts_what_differs_and_prints_three_tables():
    a, b = profile.from_code(), profile.from_dict(CARRIER)
    text = inventory.render(a, b)
    assert inventory.differing(a, b) == 17 and "(17 differ)" in text
    assert text.count("Shared code:") == 1 and text.count("Profile:") == 1 and text.count("Not generalised:") == 1
    assert "carrier has no time filter" in text and "the table pins TKT-NNNNN" in text and text.endswith("\n")


def test_the_second_source_has_no_notes_route_and_the_table_pins_the_corvane_id():
    from mocks.carrier.app import create_app
    assert not [r for r in create_app().routes if "notes" in getattr(r, "path", "")]
    schema = inventory.SCHEMA_FILE.read_text(encoding="utf-8")
    assert "TKT-" in schema and "customer_id" in schema
