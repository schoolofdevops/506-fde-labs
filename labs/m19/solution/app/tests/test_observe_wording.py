"""Pins the wording of the observe decision texts (not the rules logic)."""
from app.observe import rules


def test_alert_the_if_nobody_decides_text_starts_lowercase_because_it_follows_a_label():
    for name, d in rules.DECISIONS.items():
        assert d["if_ignored"][0].islower() and d["if_ignored"].endswith("."), name
