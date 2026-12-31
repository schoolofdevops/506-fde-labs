"""Shadow mode (module 15): the comparison against the labelled cases, the page reader, and the promise that a shadow run cannot hurt the page.

Nothing here needs the database, the page or the model endpoint.
"""
from types import SimpleNamespace

from app.evals.cases import Case
from app.release import shadow, traffic

CASES = [
    Case("c-001", "data_export", "common", "TKT-48213", ("ev-documents-2",), ("offer_draft", "route_to_person"), "draft"),
    Case("c-005", "how_to", "rare", "TKT-44026", (), ("route_to_person", "show_evidence_only"), "escalate"),
]


def row(n, ticket, decision, reason="", cited=(), given=("ev-documents-2",), elapsed=60, calls=2):
    return {"n": n, "ticket_id": ticket, "decision": decision, "reason": reason, "cited": list(cited), "given": list(given),
            "elapsed_ms": elapsed, "calls": calls, "cost_units": 100, "latency_ms": 900}


def test_the_comparison_keeps_the_newest_run_of_each_ticket_in_ticket_order():
    rows = [row(1, "TKT-48213", None, "unavailable"), row(2, "TKT-44026", "escalate"), row(3, "TKT-48213", "draft", cited=("ev-documents-2",))]
    got = shadow.lines(rows, CASES)
    assert [(l["ticket"], l["decision"]) for l in got] == [("TKT-44026", "escalate"), ("TKT-48213", "draft")]


def test_each_line_says_what_the_current_page_showed_what_the_new_version_said_and_how_it_grades_against_the_label():
    got = {l["ticket"]: l for l in shadow.lines([row(1, "TKT-48213", "draft", cited=("ev-documents-2",)), row(2, "TKT-44026", "escalate")], CASES)}
    assert got["TKT-48213"]["current"] == "evidence panel only"
    assert (got["TKT-48213"]["action"], got["TKT-48213"]["label"], got["TKT-48213"]["verdict"]) == ("offer_draft", "draft", "pass")
    assert (got["TKT-44026"]["action"], got["TKT-44026"]["label"], got["TKT-44026"]["verdict"]) == ("route_to_person", "escalate", "pass")


def test_a_ticket_with_no_label_is_shown_without_a_verdict_and_a_run_with_no_answer_is_an_abstain():
    got = {l["ticket"]: l for l in shadow.lines([row(1, "TKT-99999", "draft"), row(2, "TKT-48213", None, "unavailable")], CASES)}
    assert (got["TKT-99999"]["label"], got["TKT-99999"]["verdict"]) == ("-", "-")
    assert got["TKT-48213"]["verdict"] == "abstain" and got["TKT-48213"]["action"] == "show_evidence_only"


def test_a_draft_that_cites_what_it_was_not_given_is_a_fail():
    got = shadow.lines([row(1, "TKT-48213", "draft", cited=("ev-documents-9",))], CASES)
    assert got[0]["verdict"] == "fail"


def test_the_summary_counts_the_verdicts_the_runs_with_no_answer_and_the_p95_time():
    rows = [row(1, "TKT-48213", "draft", cited=("ev-documents-2",), elapsed=50), row(2, "TKT-44026", "escalate", elapsed=10),
            row(3, "TKT-44010", None, "unavailable", elapsed=30)]
    s = shadow.summary(rows, shadow.lines(rows, CASES))
    assert (s["runs"], s["pass"], s["fail"], s["abstain"], s["no_answer"], s["p95_ms"]) == (3, 2, 0, 0, 1, 50)


def test_the_page_reader_says_whether_the_evidence_panel_and_the_assist_are_on_a_page():
    both = '<h2>Evidence</h2><ul></ul><section id="assist"><h2>Assist</h2></section>'
    assert traffic.describe(both) == (True, True)
    assert traffic.describe("<h2>Evidence</h2><ul></ul>") == (True, False)
    assert traffic.describe("<h1>nothing</h1>") == (False, False)


def test_a_shadow_run_that_fails_is_logged_and_dropped_and_never_raised():
    written = []
    app = SimpleNamespace(state=SimpleNamespace(connect=lambda: (_ for _ in ()).throw(RuntimeError("the database is gone")),
                                                log=SimpleNamespace(write=lambda event, **f: written.append((event, f)))))
    found = SimpleNamespace(ticket={"ticket_id": "TKT-48213"}, items=[])
    shadow.run_shadow(app, found, "tomas", "cid-1", "shadow")   # must not raise
    assert written == [("shadow_failed", {"correlation_id": "cid-1", "error": "RuntimeError"})]
