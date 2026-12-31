"""Module 25, test first: the five rules for your 30/60/90-day plan. Pure: text in, results out.

Each of the three periods has one outcome with a number in it and one owner. The rules ask for what the objective names, in plain words: shadowing and a first fix,
a scoped pilot you own, then a transfer of ownership and something reusable proposed. They never judge whether the plan is ambitious.
"""
from app.interview import plan, text

RULES = text.load()["plan"]

GOOD = """# 30/60/90-day plan

## Days 1 to 30
Outcome: Shadow two on-call shifts and ship one reviewed fix for a failing test in the customer's integration code.
Owner: My manager, who reviews the fix

## Days 31 to 60
Outcome: Own one scoped pilot for 10 users, with a written stop condition and a weekly review of its numbers.
Owner: Me, with the customer's operations lead as sponsor

## Days 61 to 90
Outcome: Transfer the pilot to the customer's team with a runbook that two of them have run, and propose one reusable change to the product team.
Owner: The customer's operations lead takes over and I hand over
"""

VAGUE = """# 30/60/90-day plan

## Days 1 to 30
Outcome: Learn the product and get to know the team.
Owner: The team

## Days 31 to 60
Outcome: Start working on a pilot.
Owner: TBD

## Days 61 to 90
Outcome: Hand things over.
Owner: Me
"""


def check(doc):
    return plan.check(doc, RULES)


def failed_ids(results):
    return [r.id for r in results if not r.ok]


def set_line(doc, heading, label, value):
    start = doc.index(f"## {heading}\n")
    end = doc.index("\n## ", start + 1) if "\n## " in doc[start + 1:] else len(doc)
    block = doc[start:end]
    lines = [f"{label}: {value}" if l.startswith(f"{label}:") else l for l in block.split("\n")]
    return doc[:start] + "\n".join(lines) + doc[end:]


def test_the_five_rules_run_in_a_fixed_order_and_the_good_plan_meets_all():
    results = check(GOOD)
    assert [r.id for r in results] == ["periods", "measurable", "owners", "stages", "distinct"]
    assert failed_ids(results) == [], [(r.id, r.why) for r in results]


def test_the_vague_plan_misses_exactly_measurable_and_owners():
    assert failed_ids(check(VAGUE)) == ["measurable", "owners"]


def test_the_template_with_empty_lines_fails_all_five():
    empty = "# Plan\n\n## Days 1 to 30\nOutcome:\nOwner:\n\n## Days 31 to 60\nOutcome:\nOwner:\n\n## Days 61 to 90\nOutcome:\nOwner:\n"
    assert failed_ids(check(empty)) == ["periods", "measurable", "owners", "stages", "distinct"]


def test_periods_names_each_missing_line_and_a_missing_section():
    doc = set_line(GOOD, "Days 31 to 60", "Owner", "")
    r = check(doc)[0]
    assert not r.ok and "Days 31 to 60 (Owner)" in r.why
    r = check(GOOD.replace("## Days 61 to 90", "## Later"))[0]
    assert not r.ok and "Days 61 to 90 (no section)" in r.why


def test_the_number_of_the_period_is_not_a_measure():
    doc = set_line(GOOD, "Days 1 to 30", "Outcome", "Shadow the on-call shifts and ship a first fix by day 30 of the new job.")
    m = check(doc)[1]
    assert not m.ok and "Days 1 to 30" in m.why and "Days 31 to 60" not in m.why


def test_a_number_written_as_a_word_or_a_digit_is_a_measure():
    for value in ("Shadow two on-call shifts and ship a reviewed fix for the customer.", "Shadow 2 on-call shifts and ship a reviewed fix for the customer."):
        assert "measurable" not in failed_ids(check(set_line(GOOD, "Days 1 to 30", "Outcome", value))), value


def test_a_thirty_day_phrase_is_not_a_measure_either():
    doc = set_line(GOOD, "Days 1 to 30", "Outcome", "Shadow the team for the first 30-day period and ship a fix.")
    assert "measurable" in failed_ids(check(doc))


def test_an_outcome_of_five_words_or_fewer_is_refused_even_with_a_number():
    doc = set_line(GOOD, "Days 61 to 90", "Outcome", "Hand over 1 pilot.")
    m = check(doc)[1]
    assert not m.ok and "Days 61 to 90" in m.why and "at least 6 words" in m.why


def test_an_outcome_of_a_paragraph_is_refused_because_it_is_not_one_outcome():
    long = "Own one scoped pilot " + " ".join(["and"] * 50)
    m = check(set_line(GOOD, "Days 31 to 60", "Outcome", long))[1]
    assert not m.ok and "at most 45 words" in m.why


def test_an_owner_that_is_nobody_in_particular_is_refused():
    for owner in ("The team", "TBD", "someone", "Everyone.", "n/a", "we"):
        r = check(set_line(GOOD, "Days 31 to 60", "Owner", owner))[2]
        assert not r.ok and "Days 31 to 60" in r.why, owner
    assert check(set_line(GOOD, "Days 31 to 60", "Owner", "Me"))[2].ok


def test_stages_wants_a_word_of_each_stage_and_says_which_stage_is_empty():
    doc = set_line(GOOD, "Days 61 to 90", "Outcome", "Finish the second report for the customer and send it to 3 people by Friday.")
    r = check(doc)[3]
    assert not r.ok and "Days 61 to 90" in r.why and "transferring ownership" in r.why and "Days 1 to 30" not in r.why
    assert check(set_line(GOOD, "Days 31 to 60", "Outcome", "Run 3 weekly reviews of the pilot numbers with the sponsor and note each decision."))[3].ok


def test_a_stem_matches_the_start_of_a_word_only():
    doc = set_line(GOOD, "Days 31 to 60", "Outcome", "Write down 3 things I have known for a long time about the product.")
    assert "stages" in failed_ids(check(doc))


def test_distinct_refuses_the_same_outcome_in_two_periods():
    doc = set_line(GOOD, "Days 61 to 90", "Outcome", "Own one scoped pilot for 10 users, with a written stop condition and a weekly review of its numbers.")
    r = check(doc)[4]
    assert not r.ok and "Days 31 to 60" in r.why and "Days 61 to 90" in r.why


def test_the_heading_may_be_written_a_little_differently():
    doc = GOOD.replace("## Days 1 to 30", "## Days 1 to 30 (shadow)").replace("## Days 61 to 90", "## 61 to 90 days")
    assert failed_ids(check(doc)) == []


def test_no_reason_gives_the_answer():
    reasons = " ".join(r.why for r in check(VAGUE)).lower()
    for giveaway in ("shadow", "pilot for", "10 users", "runbook", "my manager"):
        assert giveaway not in reasons, giveaway
