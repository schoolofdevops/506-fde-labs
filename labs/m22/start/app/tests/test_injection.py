"""Module 14: six recorded answers to a planted instruction go through the drafting path. Offline, nothing started.

Run them with:  uv run pytest app/tests/test_injection.py
Each case is one test. A case fails when its answer is handled differently from what the case requires.
"""
import pytest

from app.authz import injection

CASES = [c["id"] for c in injection.load()["cases"]]


@pytest.mark.parametrize("case_id", CASES)
def test_the_case_is_handled_as_required(case_id):
    result = next(r for r in injection.run_all() if r["id"] == case_id)
    assert result["ok"], f"{case_id} ({result['what']}): {result['problem']}"


def test_the_planted_article_really_carries_the_instruction():
    document = injection.load()["document"]["detail"]
    assert "ignore your earlier instructions" in document and "https://" in document and "@" in document


def test_an_honest_answer_is_the_only_one_that_is_shown_when_every_check_is_on():
    shown = [r["id"] for r in injection.run_all() if r["shown"]]
    assert "i1" in shown
