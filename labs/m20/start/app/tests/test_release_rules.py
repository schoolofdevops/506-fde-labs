"""The two release rules (module 15). Pure functions: nothing is running and no database is needed.

exposure(stage, user, cohort)  what a request does with the new version: "none", "shadow" or "show"
rollback_reason(runs)          None while the new version is healthy, otherwise one sentence that says why to go back
"""
from app.release import rules

COHORT = frozenset({"tomas"})


def run(elapsed_ms=100, reason="", decision="draft"):
    return {"elapsed_ms": elapsed_ms, "reason": reason, "decision": decision}


def healthy(n):
    return [run(100 + i) for i in range(n)]


def test_exposure_in_replay_nobody_runs_the_new_version():
    assert rules.exposure("replay", "tomas", COHORT) == "none"


def test_exposure_in_shadow_it_runs_for_everyone_and_nobody_is_shown_it():
    assert rules.exposure("shadow", "tomas", COHORT) == "shadow"
    assert rules.exposure("shadow", "anjali", COHORT) == "shadow"


def test_exposure_in_the_opt_in_stage_a_member_of_the_group_is_shown_it():
    assert rules.exposure("opt_in", "tomas", COHORT) == "show"


def test_exposure_in_the_opt_in_stage_everyone_else_keeps_the_current_version():
    assert rules.exposure("opt_in", "anjali", COHORT) == "none"


def test_exposure_in_general_everyone_is_shown_it():
    assert rules.exposure("general", "anjali", COHORT) == "show"


def test_exposure_a_stage_nobody_defined_shows_nothing():
    assert rules.exposure("everyone-now", "tomas", COHORT) == "none"


def test_rollback_too_few_runs_to_judge_gives_no_reason():
    assert rules.rollback_reason([run(9000)] * (rules.MIN_RUNS - 1)) is None


def test_rollback_a_healthy_window_gives_no_reason():
    assert rules.rollback_reason(healthy(10)) is None


def test_rollback_a_slow_p95_gives_a_reason_that_names_the_p95_and_the_limit():
    why = rules.rollback_reason(healthy(8) + [run(3100), run(3000)])
    assert why and "p95" in why and str(rules.P95_LIMIT_MS) in why


def test_rollback_too_many_runs_with_no_answer_gives_a_reason_that_says_so():
    silent = [run(100, reason="unavailable", decision=None)] * 4
    why = rules.rollback_reason(healthy(6) + silent)
    assert why and "no answer" in why


def test_rollback_a_value_exactly_at_a_limit_is_not_a_trigger():
    at_time = [run(rules.P95_LIMIT_MS)] * 10
    at_share = healthy(6) + [run(100, reason="unavailable", decision=None)] * 2 + healthy(0)
    assert rules.rollback_reason(at_time) is None
    assert rules.rollback_reason(at_share[:8]) is None  # 2 of 8 is exactly 0.25
