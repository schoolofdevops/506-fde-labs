"""The ticket page with the placement setting (module 18). These tests open the ticket page, which reads the access list and the saved
copies from the lab database, so the database must be up (make m18-migrate) and the tickets synced."""
from dataclasses import replace

from fastapi.testclient import TestClient

from app.adoption import layout
from app.main import create_app
from app.settings import Settings


def blocks(settings, placement):
    cfg = replace(settings, generation_enabled=True, assist_placement=placement)
    with TestClient(create_app(cfg)) as c:
        return layout.live_blocks(c.get("/tickets/TKT-48213").text)


def test_by_default_the_assist_is_below_the_note_box_as_before(settings):
    assert blocks(settings, "after_note") == ["ticket", "evidence", "note", "assist"]


def test_with_the_setting_the_assist_is_above_the_note_box(settings):
    assert blocks(settings, "before_note") == ["ticket", "evidence", "assist", "note"]


def test_a_placement_nobody_defined_leaves_the_page_as_it_was(settings):
    assert blocks(settings, "sideways") == ["ticket", "evidence", "note", "assist"]


def test_the_setting_is_read_from_the_environment_and_defaults_to_after_note():
    base = {"TICKETING_BASE_URL": "http://x:1", "TICKETING_API_TOKEN": "t"}
    assert Settings.from_env(env_file=None, environ=base).assist_placement == "after_note"
    assert Settings.from_env(env_file=None, environ={**base, "ASSIST_PLACEMENT": "Before_Note"}).assist_placement == "before_note"
