"""Module 13: the facts for an architecture review are read from the code and the settings. Offline."""
from pathlib import Path

from app.ai.switches import Switches
from app.review import collect, row_removers, tables
from app.settings import APP_DIR, Settings

SENTINEL = "SENTINEL-NOT-A-REAL-VALUE-9f2c"


def cfg(**more):
    return Settings(ticketing_base_url="http://127.0.0.1:8610", ticketing_api_token="lab-sandbox-token-not-real",
                    log_file=Path("var/app.log"), **more)


def facts(**more):
    return dict(collect(cfg(**more), Switches(generation=True, external=True), APP_DIR))


def test_the_seven_questions_come_in_the_order_the_review_asks_them():
    assert [q for q, _ in collect(cfg(), None, APP_DIR)] == ["Identity", "Role mapping", "Data movement", "Retention",
                                                              "Model access", "Secrets", "Support access"]


def test_a_secret_value_is_never_printed():
    text = " ".join(" ".join(lines) for _, lines in collect(cfg(model_api_key=SENTINEL), None, APP_DIR))
    assert SENTINEL not in text and "model_api_key" in text and "NOT a placeholder" in text


def test_what_is_not_built_is_said_in_those_words():
    got = facts()
    assert any("not built" in l for l in got["Identity"]) and any("not built" in l for l in got["Retention"])
    assert any("not built" in l for l in got["Support access"]) and any("not built" in l for l in got["Secrets"])


def test_the_roles_come_from_the_identity_file():
    lines = " ".join(facts()["Role mapping"])
    for role in ("analyst", "support_lead", "admin", "security_reviewer"):
        assert role in lines


def test_the_tables_and_the_statements_that_remove_rows_are_found_in_the_code():
    assert {"synced_tickets", "settings", "audit_log", "usage_events"} <= set(tables(APP_DIR))
    assert row_removers(APP_DIR)


def test_the_hosts_a_model_call_may_go_to_are_listed_as_set():
    assert "models.example" in " ".join(facts(model_allowed_hosts=("models.example",))["Data movement"])
