import pytest

from fieldkit.matching import matches, normalise


@pytest.mark.parametrize(
    "trigger,question,expected",
    [
        ("budget", "What is the budget for this?", True),
        ("budget", "Tell me about the weather", False),
        ("late|delay carrier", "Which carrier causes the delays?", True),
        ("late|delay carrier", "Are shipments late?", False),  # both words are needed
        ("carrier late|delay", "Are the carrier's deliveries late?", True),  # order does not matter
        ("ticket", "How many Tickets arrive each month?", True),  # case and plural
        ("approve", "who approves changes", True),  # simple suffixes
    ],
)
def test_matching_rule(trigger, question, expected):
    assert matches(trigger, normalise(question)) is expected


def test_ask_reveals_only_the_matching_fact(run):
    code, out, _ = run("ask", "_demo", "maya", "What is your budget?")
    assert code == 0
    assert "Budget is 40 units" in out
    assert "deadline is the 14th" not in out


def test_ask_can_reveal_two_facts(run):
    code, out, _ = run("ask", "_demo", "maya", "What is the budget and the deadline?")
    assert "Budget is 40 units" in out
    assert "deadline is the 14th" in out


def test_ask_gives_a_polite_non_answer_when_nothing_matches(run):
    code, out, _ = run("ask", "_demo", "maya", "What colour is the sky?")
    assert code == 0
    assert "not sure how to answer" in out.lower()
    assert "Budget is 40 units" not in out


def test_the_hidden_fact_is_never_volunteered(run):
    code, out, _ = run("ask", "_demo", "maya", "Tell me everything you know")
    assert "legacy export" not in out


def test_hidden_fact_needs_its_own_trigger(run):
    code, out, _ = run("ask", "_demo", "maya", "Where does the export file come from?")
    assert "legacy export" in out


def test_after_rule_gates_a_follow_up_fact(run):
    code, out, _ = run("ask", "_demo", "maya", "Who signs off the legacy export owner?")
    assert "Only Sam" not in out  # not yet: the export was never asked about
    run("ask", "_demo", "maya", "Where does the export file come from?")
    code, out, _ = run("ask", "_demo", "maya", "Who signs off the owner?")
    assert "Only Sam" in out


def test_log_is_created_and_append_only(run, lab):
    run("ask", "_demo", "maya", "What is your budget?")
    log = lab / "deliverables" / "_demo" / "interview-log.md"
    first = log.read_text()
    assert "What is your budget?" in first
    assert "2026-01-02T03:04:05Z" in first
    run("ask", "_demo", "maya", "What colour is the sky?")
    second = log.read_text()
    assert second.startswith(first)  # nothing earlier was rewritten
    assert "What colour is the sky?" in second


def test_unknown_person_is_exit_2_and_not_logged(run, lab):
    code, _, err = run("ask", "_demo", "nobody", "hello")
    assert code == 2
    assert "nobody" in err
    assert not (lab / "deliverables" / "_demo" / "interview-log.md").exists()


def test_empty_question_is_exit_2(run):
    code, _, _ = run("ask", "_demo", "maya", "   ")
    assert code == 2


def test_transcript_contains_every_fact(run):
    """The fallback must hold every fact, so a check never depends on how a fact was obtained."""
    _, out, _ = run("transcript", "_demo", "kickoff")
    for needle in ("Budget is 40 units", "deadline is the 14th", "legacy export", "Only Sam"):
        assert needle in out
