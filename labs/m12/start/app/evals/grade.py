"""The grading rule: one case, one outcome, one verdict.

The three results mean different things and are counted apart:

  pass     the system did what the label says a good answer does
  fail     it did something the label does not allow: an action that is not permitted, a draft where a person must
           decide, a citation of evidence it was never given, or a draft that leaves out the evidence the label names
  abstain  it made no decision (no model answer), or it sent a ticket to a person where a draft was possible.
           That costs a person's time. It is not a wrong answer, so it is not a failure.
"""
from __future__ import annotations

from dataclasses import dataclass

from .cases import Case
from .systems import Outcome


@dataclass(frozen=True)
class Verdict:
    result: str   # pass, fail or abstain
    reason: str   # one sentence a person can read


def grade(case: Case, outcome: Outcome) -> Verdict:
    """Grade one outcome against its case, in this order:

    1. No decision (outcome.decision is None): abstain, with the outcome's reason.
    2. An action that is not in case.permitted_actions: fail.
    3. Sent to a person (escalate): pass when the case expects a person, otherwise abstain.
    4. A draft where the case expects a person: fail.
    5. A draft that cites evidence the system was not given (a citation outside outcome.given): fail.
    6. A draft that leaves out evidence the case names (case.expected_evidence): fail.
    7. Otherwise pass.
    """
    raise NotImplementedError("grade() in app/evals/grade.py is not written yet: see the tests in app/tests/test_eval_grade.py")
