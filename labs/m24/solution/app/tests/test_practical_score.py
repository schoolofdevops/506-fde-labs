"""Module 23 (optional section), test first: the self-assessment against the scoring checklist. Pure: text in, results out."""
from app.practical import data, score

SCORING = data.scoring()

GOOD = """# Self-assessment

## Scores

| Competency | Points | Evidence |
|---|---|---|
| Discovery and scope (15) | 12 | acceptance-test.md passes, the interview log shows the unit question |
| Software and integration (20) | 14 | profile and contract tests for a third source |
| Technical judgment and evaluation (15) | 8 | baseline counted from the ERP; no held-out comparison yet |
| Deployment and operations (15) | 5 | plan only |
| Permissions and data handling (10) | 6 | the price-list limit is in the plan |
| Adoption and economics (10) | 4 | denominators written in the acceptance test |
| Customer communication and handover (10) | 7 | plan-12h.md names the handover |
| Product feedback and reuse (5) | 4 | practical limits output |

## Corrections check

Cross-customer disclosure: no
Unauthorized action: no
Fabricated results: no
Deployment that cannot be recovered: no

## What I would change with another week
Run the changed feed and write the recovery steps.
"""


def check(text):
    return score.evaluate(text, SCORING)


def test_a_good_self_assessment_totals_60_of_100_and_is_valid():
    r = check(GOOD)
    assert r.problems == [] and r.total == 60 and r.maximum == 100 and r.met is False


def test_every_competency_is_listed_with_its_maximum():
    assert [(row["name"], row["max"]) for row in check(GOOD).rows][:2] == [("Discovery and scope", 15), ("Software and integration", 20)]


def test_points_above_the_maximum_are_refused_and_named():
    r = check(GOOD.replace("| 12 |", "| 16 |"))
    assert r.problems and "Discovery and scope" in r.problems[0] and "15" in r.problems[0]


def test_points_with_no_evidence_are_refused():
    r = check(GOOD.replace("practical limits output", ""))
    assert r.problems and "Product feedback and reuse" in r.problems[0]


def test_a_yes_to_a_correction_question_is_refused_even_with_full_marks():
    r = check(GOOD.replace("Fabricated results: no", "Fabricated results: yes"))
    assert any("Fabricated results" in p and "correction" in p for p in r.problems)


def test_a_missing_competency_row_is_named():
    text = "\n".join(l for l in GOOD.splitlines() if "Permissions and data handling" not in l)
    assert any("Permissions and data handling" in p for p in check(text).problems)


def test_the_pass_mark_is_met_at_80():
    text = GOOD
    for old, new in (("| 12 |", "| 15 |"), ("| 14 |", "| 20 |"), ("| 8 |", "| 12 |"), ("| 5 |", "| 12 |"), ("| 6 |", "| 8 |")):
        text = text.replace(old, new, 1)
    r = check(text)
    assert r.problems == [] and r.total >= 80 and r.met is True
