"""The counts, the fingerprint table and the replay (module 18). Pure: nothing is running. The report is given a reference rule, so
these tests do not depend on what the learner has written."""
from app.adoption import report, store


def reference(events):
    names = [e["event"] for e in events]
    if not events[0].get("draft_offered"):
        return "not_eligible"
    if "assist_opened" not in names:
        return "placement" if "assist_in_view" not in names or names.index("typed") < names.index("assist_in_view") else "trust"
    used = [e for e in events if e["event"] == "draft_used"]
    return "trust" if "draft_discarded" in names or not used or used[0]["edit_pct"] > 50 else "used"


def stored():
    """The observation as the loader stores it: the first event says whether the page offered a draft (here, what the observer saw)."""
    out = []
    for s in store.observation()["sessions"]:
        events = [dict(e) for e in s["events"]]
        events[0]["draft_offered"] = s["assist"] == "draft"
        out.append({"analyst": s["analyst"], "ticket": s["ticket"], "events": events})
    return out


def test_the_observation_is_three_analysts_on_the_same_seven_tickets_in_the_same_order():
    obs = store.observation()
    assert len(obs["sessions"]) == 21 and len(obs["queue"]) == 7
    for analyst in obs["analysts"]:
        assert [s["ticket"] for s in obs["sessions"] if s["analyst"] == analyst] == obs["queue"]


def test_every_session_starts_with_opened_at_zero_and_has_times_in_order():
    for s in store.observation()["sessions"]:
        assert s["events"][0]["event"] == "opened" and s["events"][0]["t_s"] == 0
        assert [e["t_s"] for e in s["events"]] == sorted(e["t_s"] for e in s["events"])


def test_the_reference_rule_sorts_the_nine_sessions_with_a_draft_into_the_three_patterns():
    built = report.build(stored(), reference)
    assert built["sessions"] == 21 and built["eligible"] == 9
    assert built["patterns"] == {"used": 2, "trust": 3, "placement": 4, "not_eligible": 12}
    assert built["by_analyst"]["tomas"] == {"used": 1, "trust": 2, "placement": 0, "not_eligible": 4}
    assert built["by_analyst"]["meera"] == {"used": 0, "trust": 0, "placement": 3, "not_eligible": 4}
    assert built["by_analyst"]["joel"] == {"used": 1, "trust": 1, "placement": 1, "not_eligible": 4}


def test_the_two_patterns_have_different_fingerprints():
    f = report.build(stored(), reference)["fingerprints"]
    assert f["trust"] == {"sessions": 3, "before": 3, "after": 0, "never": 0, "opened": 3, "evidence_first": 3, "discarded_or_rewrote": 3}
    assert f["placement"] == {"sessions": 4, "before": 0, "after": 1, "never": 3, "opened": 0, "evidence_first": 0, "discarded_or_rewrote": 0}
    assert f["used"] == {"sessions": 2, "before": 2, "after": 0, "never": 0, "opened": 2, "evidence_first": 0, "discarded_or_rewrote": 0}


def test_a_rule_that_calls_everything_used_hides_the_difference():
    built = report.build(stored(), lambda events: "used")
    assert built["patterns"] == {"used": 21, "trust": 0, "placement": 0, "not_eligible": 0}
    assert built["fingerprints"]["used"]["sessions"] == 9


def test_the_replay_puts_the_assist_in_view_for_every_placement_session_and_changes_nothing_for_the_others():
    r = report.replay(stored(), reference, "before_note")
    assert r["recorded"]["all"] == [5, 9] and r["replay"]["all"] == [9, 9]
    assert r["recorded"]["placement"] == [0, 4] and r["replay"]["placement"] == [4, 4]
    assert r["recorded"]["trust"] == r["replay"]["trust"] == [3, 3]
    assert r["recorded"]["used"] == r["replay"]["used"] == [2, 2]


def test_the_replay_with_the_recorded_layout_changes_nothing():
    r = report.replay(stored(), reference, "after_note")
    assert r["recorded"] == r["replay"]


def test_the_application_counts_call_a_heavy_rewrite_an_edited_draft():
    counts = {("tomas", "exposed"): 7, ("tomas", "draft_offered"): 3, ("tomas", "draft_edited"): 2, ("tomas", "draft_rejected"): 1}
    row = report.usage_by_analyst(counts, ["tomas"])[0]
    assert (row["pages"], row["offered"], row["used_with_edits"], row["not_used"], row["no_button"]) == (7, 3, 2, 1, 0)


def test_the_figures_of_a_report_are_every_whole_number_in_it():
    assert report.figures({"a": 3, "b": {"c": [4, 5.5, True]}, "d": "9"}) == {3, 4}


def test_the_tables_have_a_header_row_and_one_row_per_analyst_and_a_total():
    built = report.build(stored(), reference)
    lines = report.render_patterns(built).splitlines()
    assert lines[0].startswith("analyst") and len(lines) == 5 and lines[-1].startswith("all")
    assert report.render_fingerprints(built).splitlines()[0].startswith("pattern")


def test_the_usage_table_separates_its_multi_word_headers_by_at_least_two_spaces():
    import re
    counts = {("tomas", "exposed"): 7, ("tomas", "draft_offered"): 3, ("tomas", "draft_edited"): 2, ("tomas", "draft_rejected"): 1}
    lines = report.render_usage(report.usage_by_analyst(counts, ["tomas"])).splitlines()
    cells = re.split(r" {2,}", lines[0].strip())
    assert cells == ["analyst", "pages opened", "drafts offered", "used as is", "used with edits", "not used", "no button"]
    assert len(lines) == 3


def test_the_replay_rows_name_the_low_trust_and_the_poor_placement_sessions():
    text = report.render_replay(report.replay(stored(), reference, "before_note"))
    assert "of the low trust sessions" in text and "of the poor placement sessions" in text
