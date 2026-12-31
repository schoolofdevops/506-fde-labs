"""The release state (module 15): the stage, the opt-in group, the runs, the gate records and the rule for moving forward.

The rule for moving forward is a pure function and is tested with nothing running. The rest uses a throw-away schema in the lab
database and is skipped when the database is not running (make db-up).
"""
import socket
from dataclasses import replace

import pytest

from app.connector import store as ticket_store
from app.release import rules, state
from app.settings import Settings

COHORT = frozenset({"tomas"})


def move(current, target, **given):
    base = dict(gate_ok=True, generation_on=True, cohort=COHORT, runs=[{"elapsed_ms": 100, "reason": "", "decision": "draft"}] * 6, trigger=None)
    return state.advance_refusal(current, target, **{**base, **given})


# --- the rule for moving forward (pure) ------------------------------------------------------------------

def test_move_to_a_stage_nobody_defined_is_refused():
    assert "unknown stage" in move("replay", "everyone-now")


def test_move_back_is_always_allowed_even_without_a_gate_or_with_generation_off():
    assert move("general", "shadow", gate_ok=False, generation_on=False) is None
    assert move("opt_in", "replay", gate_ok=False) is None


def test_move_forward_skipping_a_stage_is_refused():
    assert "one stage at a time" in move("replay", "opt_in")


def test_move_forward_without_a_passing_gate_for_this_code_is_refused():
    assert "release gate" in move("replay", "shadow", gate_ok=False)


def test_move_forward_with_generation_switched_off_is_refused_and_says_how_to_switch_it_on():
    why = move("replay", "shadow", generation_on=False)
    assert "switched off" in why and "GENERATION_ENABLED" in why


def test_move_from_replay_to_shadow_needs_only_the_gate_and_generation():
    assert move("replay", "shadow", cohort=frozenset(), runs=[]) is None


def test_move_to_opt_in_needs_enough_shadow_runs():
    why = move("shadow", "opt_in", runs=[{}] * (rules.MIN_RUNS - 1))
    assert why and str(rules.MIN_RUNS) in why


def test_move_to_opt_in_is_refused_while_the_trigger_is_tripped_and_says_why():
    assert "p95 is 4000 ms" in move("shadow", "opt_in", trigger="the p95 is 4000 ms")


def test_move_to_opt_in_needs_someone_in_the_group():
    assert "group is empty" in move("shadow", "opt_in", cohort=frozenset())


def test_move_to_opt_in_with_runs_a_group_and_no_trigger_is_allowed():
    assert move("shadow", "opt_in") is None


def test_move_to_general_needs_runs_from_the_opt_in_group_and_no_trigger():
    assert move("opt_in", "general", runs=[]) is not None
    assert move("opt_in", "general", trigger="a reason") is not None
    assert move("opt_in", "general") is None


# --- the tables, in a throw-away schema ----------------------------------------------------------------------

def database_is_up() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 5460), timeout=0.4):
            return True
    except OSError:
        return False


@pytest.fixture
def db():
    if not database_is_up():
        pytest.skip("the lab database is not running (make db-up)")
    conn = ticket_store.connect(Settings.db_dsn, schema="pg_temp")
    yield conn
    conn.close()


@pytest.fixture
def released(db):
    state.migrate(db)
    return db


def put_run(db, **over):
    fields = dict(mode="shadow", stage="shadow", ticket_id="TKT-48213", actor="tomas", correlation_id="r-1", decision="draft", reason="",
                  source="recording", calls=2, cost_units=700, latency_ms=900, elapsed_ms=60, cited=["ev-documents-2"], given=["ev-documents-2"])
    return state.record_run(db, **{**fields, **over})


def test_without_the_tables_the_page_is_not_under_release_control(db):
    assert state.control(db).present is False


def test_migrate_creates_the_tables_with_stage_replay_and_an_empty_group(released):
    ctl = state.control(released)
    assert (ctl.present, ctl.stage, ctl.cohort) == (True, "replay", frozenset())


def test_a_stage_and_a_group_are_kept(released):
    state.set_stage(released, "shadow", "kenji")
    state.add_cohort(released, "tomas", "kenji")
    state.add_cohort(released, "tomas", "kenji")  # twice is the same person once
    ctl = state.control(released)
    assert (ctl.stage, ctl.cohort) == ("shadow", frozenset({"tomas"}))


def test_the_database_refuses_a_stage_nobody_defined(released):
    import psycopg
    with pytest.raises(psycopg.errors.CheckViolation):
        state.set_stage(released, "everyone-now", "kenji")


def test_runs_come_back_oldest_first_and_only_the_last_ones_asked_for(released):
    for i in range(5):
        put_run(released, correlation_id=f"r-{i}", elapsed_ms=10 * i)
    got = state.recent_runs(released, 3)
    assert [r["correlation_id"] for r in got] == ["r-2", "r-3", "r-4"]
    assert got[0]["cited"] == ["ev-documents-2"] and got[0]["given"] == ["ev-documents-2"]


def test_runs_can_be_asked_for_by_mode(released):
    put_run(released, mode="shadow", correlation_id="s")
    put_run(released, mode="served", correlation_id="v")
    assert [r["correlation_id"] for r in state.recent_runs(released, 10, "served")] == ["v"]


def test_a_gate_counts_only_for_the_code_it_passed_and_only_while_it_is_the_latest(released):
    assert state.gate_ok(released, "aaa") is False
    state.record_gate(released, "aaa", True, "4 of 4 checks")
    assert state.gate_ok(released, "aaa") is True
    assert state.gate_ok(released, "bbb") is False      # the code changed since
    state.record_gate(released, "aaa", False, "tests failed")
    assert state.gate_ok(released, "aaa") is False      # a later failing run withdraws the pass


def test_reset_puts_back_stage_replay_and_empties_the_group_the_runs_and_the_gates(released):
    state.set_stage(released, "opt_in", "kenji")
    state.add_cohort(released, "tomas", "kenji")
    put_run(released)
    state.record_gate(released, "aaa", True, "ok")
    state.reset(released)
    assert state.control(released).stage == "replay" and state.control(released).cohort == frozenset()
    assert state.recent_runs(released, 10) == [] and state.latest_gate(released) is None


def test_migrate_down_removes_the_tables_and_up_again_gives_back_stage_replay(released):
    state.set_stage(released, "general", "kenji")
    state.migrate_down(released)
    assert state.control(released).present is False
    state.migrate(released)
    assert state.control(released).stage == "replay"


def test_the_round_trip_check_goes_up_down_and_up_and_names_each_step(db):
    steps = state.round_trip(db)
    assert steps == ["up: the four release tables exist, stage replay", "down: no release table is left", "up again: the four release tables exist, stage replay"]


def test_release_control_is_off_unless_the_environment_says_on():
    base = {"TICKETING_BASE_URL": "http://x", "TICKETING_API_TOKEN": "t"}
    assert Settings.from_env(None, base).release_control is False
    assert Settings.from_env(None, {**base, "RELEASE_CONTROL": "on"}).release_control is True
    assert replace(Settings.from_env(None, base), release_control=True).release_control is True
