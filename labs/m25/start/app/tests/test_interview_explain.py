"""Module 25, test first: the five rules for your explanation of the failing test. Pure: text in, results out.

The rules read the explanation against the real cause: the test that failed and the two numbers it printed, the field that changed, what it looks like now, what the
code did with it, the fix and how you know. A reason says what is missing and never writes the sentence for you.
"""
from app.interview import explain, text

RULES = text.load()["explain"]
GOT, EXPECTED = 30, 4

GOOD = """# Explanation of the failing test

## What failed
test_four_orders_are_expedited failed on assert 30 == 4: the reader found 30 expedited orders and the ERP's own data has 4.

## Why it failed
The ERP now sends expedited as the text "Y" or "N" instead of true and false. The reader called bool() on it, and any non-empty text is true, so "N" became True and every order looked expedited.

## The fix
I changed the reader to compare the value: "Y" is true, "N" is false, a real true or false still works, and anything else is refused.

## How I know
I wrote a test of my own first and saw it fail, then it and the shipped tests passed. The old answer with true and false still reads.
"""

VAGUE = """# Explanation of the failing test

## What failed
A test failed with a wrong number.

## Why it failed
There was a bug in the code that reads the answer.

## The fix
I fixed the bug.

## How I know
The tests pass now.
"""


def check(doc, got=GOT, expected=EXPECTED):
    return explain.check(doc, got, expected, RULES)


def failed_ids(results):
    return [r.id for r in results if not r.ok]


def with_section(doc, heading, body):
    start = doc.index(f"## {heading}\n") + len(f"## {heading}\n")
    end = doc.index("\n## ", start) if "\n## " in doc[start:] else len(doc)
    return doc[:start] + body + "\n" + doc[end:]


def test_the_five_rules_run_in_a_fixed_order_and_the_good_explanation_meets_all():
    results = check(GOOD)
    assert [r.id for r in results] == ["failed", "cause", "fix", "proof", "short"]
    assert failed_ids(results) == [], [(r.id, r.why) for r in results]


def test_the_vague_explanation_fails_all_five():
    assert failed_ids(check(VAGUE)) == ["failed", "cause", "fix", "proof", "short"]


def test_the_template_with_only_comments_fails_all_five():
    template = "# Explanation\n\n## What failed\n<!-- name it -->\n\n## Why it failed\n<!-- why -->\n\n## The fix\n<!-- fix -->\n\n## How I know\n<!-- proof -->\n"
    assert failed_ids(check(template)) == ["failed", "cause", "fix", "proof", "short"]


def test_failed_accepts_the_name_of_either_failing_test_written_with_underscores_or_spaces():
    for name in ("test_the_rush_list_names_the_four_flagged_orders", "test the rush list names the four flagged orders", "TEST_FOUR_ORDERS_ARE_EXPEDITED"):
        assert "failed" not in failed_ids(check(with_section(GOOD, "What failed", f"{name} did not pass, and I looked at the answer next to the old one."))), name


def test_failed_accepts_the_two_numbers_of_the_assertion_without_a_test_name():
    assert "failed" not in failed_ids(check(with_section(GOOD, "What failed", "A test of the expedited count said 30 where 4 was expected, so something counted every order.")))


def test_failed_refuses_one_number_and_the_name_of_a_test_that_did_not_fail():
    assert "failed" in failed_ids(check(with_section(GOOD, "What failed", "The count came out as 30 when I ran the tests on the new answer from the ERP.")))
    assert "failed" in failed_ids(check(with_section(GOOD, "What failed", "test_the_old_answer_still_reads failed when I ran the tests on the new answer.")))


def test_failed_uses_the_numbers_it_is_given_not_fixed_ones():
    assert "failed" not in failed_ids(check(with_section(GOOD, "What failed", "The assertion said 12 where 3 was expected, so the reader counted too many orders."), got=12, expected=3))
    assert "failed" in failed_ids(check(with_section(GOOD, "What failed", "The assertion said 30 where 4 was expected, so the reader counted too many orders."), got=12, expected=3))


def test_cause_needs_the_field_what_it_looks_like_now_and_what_the_code_did_with_it():
    parts = {
        "name the field": "The ERP changed one of its answers and the reader called bool() on it, and any non-empty text is true, so every order looked rush.",
        "looks like now": "The reader called bool() on the expedited field, and any non-empty value is true, so every order looked rush after the update.",
        "the code did": "The ERP now sends expedited as the text Y or N, so the reader got a value that it was not written for and every order looked rush.",
    }
    for missing, why in parts.items():
        results = check(with_section(GOOD, "Why it failed", why))
        cause = next(r for r in results if r.id == "cause")
        assert not cause.ok and missing in cause.why, (missing, cause.why)


def test_cause_refuses_a_cause_that_blames_something_else():
    blame = "The quantity of some orders was written as a string and the date of the promise moved, so the reader got the wrong totals in the report."
    assert "cause" in failed_ids(check(with_section(GOOD, "Why it failed", blame)))


def test_fix_needs_the_value_and_an_action():
    assert "fix" in failed_ids(check(with_section(GOOD, "The fix", "I changed the reader so it works with the new answer and the tests pass again now.")))
    assert "fix" in failed_ids(check(with_section(GOOD, "The fix", "I compare the value of the field in the reader and refuse anything unexpected there.")))
    assert "fix" not in failed_ids(check(with_section(GOOD, "The fix", "The reader now compares the field with Y and treats everything else as no, apart from real booleans.")))


def test_proof_needs_a_test_and_the_old_answer():
    assert "proof" in failed_ids(check(with_section(GOOD, "How I know", "I ran the program and looked at the output and it said four orders were rush.")))
    assert "proof" in failed_ids(check(with_section(GOOD, "How I know", "I wrote a test of my own first and it failed, then it passed after the change.")))
    assert "proof" not in failed_ids(check(with_section(GOOD, "How I know", "My own test failed first and passed after, and the test of the old answer passes before and after.")))


def test_short_names_a_section_with_too_few_words_and_the_count():
    results = check(with_section(GOOD, "The fix", "I compared Y."))
    short = next(r for r in results if r.id == "short")
    assert not short.ok and "The fix (3 of 8 words)" in short.why


def test_short_refuses_an_explanation_over_the_word_limit():
    padded = with_section(GOOD, "How I know", GOOD.split("## How I know\n")[1].strip() + " " + " ".join(["word"] * 250))
    short = next(r for r in check(padded) if r.id == "short")
    assert not short.ok and "over 250 words" in short.why


def test_a_missing_heading_counts_as_zero_words():
    short = next(r for r in check(GOOD.replace("## How I know", "## Proof")) if r.id == "short")
    assert not short.ok and "How I know (0 of 8 words)" in short.why


def test_no_reason_gives_the_answer():
    reasons = " ".join(r.why for r in check(VAGUE)).lower()
    for giveaway in ("expedited", "bool", "truthy", "non-empty", "compare", '"y"', "30", "test_four"):
        assert giveaway not in reasons, giveaway


def test_the_counted_numbers_come_from_the_changed_answer_not_from_a_figure_in_a_file():
    got, expected = explain.real_numbers()
    assert (got, expected) == (30, 4)
