"""Can this role run this runbook step as written (module 21). Pure: nothing is running.

refusal(step, role, grants)    None when the role can run the step, otherwise one sentence that starts "step <number>:"
"""
from app.handover import perms
from app.handover.rules import refusal
from app.handover.runbook import Step


def step(run: str, n: int = 4) -> Step:
    return Step(n=n, title="A step", topic="report", run=run, expect="something")


ROLLBACK = 'uv run python -m app.release rollback --reason "reverse demo"'
TRAFFIC = "uv run python -m app.release traffic --as tomas"


def test_a_known_command_run_by_the_role_it_is_for_is_fine():
    assert refusal(step("uv run python -m app.observe report"), "admin") is None


def test_a_command_with_flags_and_a_quoted_reason_is_fine():
    assert refusal(step(ROLLBACK), "admin") is None


def test_a_command_for_the_vendor_engineer_is_fine_for_the_vendor_engineer():
    assert refusal(step(TRAFFIC), "vendor_engineer") is None


def test_a_grant_for_exactly_that_command_lets_the_administrator_run_it():
    grant = perms.Grant("kenji", "app.release traffic --as tomas", "farah", "to see what analysts are shown")
    assert refusal(step(TRAFFIC), "admin", (grant,)) is None


def test_a_step_with_no_command_is_refused_and_says_which_step():
    msg = refusal(step("", n=4), "admin")
    assert msg is not None and msg.startswith("step 4:") and "has no command" in msg


def test_a_blank_command_is_the_same_as_none():
    msg = refusal(step("   ", n=2), "admin")
    assert msg is not None and "has no command" in msg


def test_a_command_name_that_no_longer_exists_is_refused_by_name():
    msg = refusal(step("uv run python -m app.observe summary", n=3), "admin")
    assert msg is not None and msg.startswith("step 3:") and "no such command" in msg and "app.observe summary" in msg


def test_a_module_the_application_does_not_have_is_refused():
    msg = refusal(step("uv run python -m app.vendor_tools refresh"), "admin")
    assert msg is not None and "no such command" in msg and "app.vendor_tools refresh" in msg


def test_a_command_for_the_vendor_engineer_is_refused_for_the_administrator_and_names_both_roles():
    msg = refusal(step(TRAFFIC, n=6), "admin")
    assert msg is not None and msg.startswith("step 6:") and "vendor_engineer" in msg and "admin" in msg


def test_a_grant_for_a_different_command_does_not_help():
    grant = perms.Grant("kenji", "app.release gate --only evaluation", "farah", "reason")
    assert refusal(step(TRAFFIC), "admin", (grant,)) is not None


def test_a_grant_for_the_same_command_with_other_arguments_does_not_help():
    grant = perms.Grant("kenji", "app.release traffic --as meera", "farah", "reason")
    assert refusal(step(TRAFFIC), "admin", (grant,)) is not None


def test_a_path_on_another_machine_is_refused():
    msg = refusal(step("uv run python -m app.connector sync --state /home/dmitri/state.json"), "admin")
    assert msg is not None and "another machine" in msg and "/home/dmitri/state.json" in msg


def test_a_refusal_is_a_sentence_for_a_person_not_a_python_value():
    msg = refusal(step("uv run python -m app.observe summary"), "admin")
    assert isinstance(msg, str) and "Step(" not in msg and "{" not in msg and "Traceback" not in msg
