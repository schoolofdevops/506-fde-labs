"""Reading the runbook and the permission table (module 21). Pure: nothing is running."""
import importlib.util
from pathlib import Path

from fieldkit.paths import pack_dir

from app.handover import perms, runbook


def starter() -> runbook.Runbook:
    return runbook.parse((pack_dir("support") / "docs" / "runbook.template.md").read_text(encoding="utf-8"))


def test_the_starter_runbook_has_ten_steps_in_order_with_an_owner_from_the_vendor():
    rb = starter()
    assert [s.n for s in rb.steps] == list(range(1, 11))
    assert rb.owner == "dmitri" and rb.problems == ()


def test_each_step_has_a_topic_a_command_and_what_to_expect():
    for s in starter().steps:
        assert s.topic and s.run.startswith("uv run python -m app.") and s.expect and s.on_fail, s.n


def test_a_command_with_a_quoted_reason_keeps_the_reason_together():
    s = next(s for s in starter().steps if s.topic == "revoke")
    assert perms.lookup(s.run).tokens == ("app.handover", "revoke", "joel", "--reason", "left the team")


def test_the_starter_runbook_has_no_step_for_the_rollback_and_every_other_job_is_there():
    assert runbook.missing_topics(starter()) == ["rollback"]


def test_the_starter_runbook_names_one_command_the_application_does_not_have_and_one_for_the_vendor_engineer():
    rb = starter()
    unknown = [s.n for s in rb.steps if perms.lookup(s.run) is None]
    vendor_only = [s.n for s in rb.steps if (c := perms.lookup(s.run)) is not None and "admin" not in c.roles]
    assert unknown == [3] and vendor_only == [6]


def test_a_step_number_that_appears_twice_is_a_problem_and_a_missing_steps_section_is_too():
    text = "## Owner\n\nkenji\n\n## Steps\n\n### Step 1. A\n\n- run: x\n\n### Step 1. B\n\n- run: y\n"
    assert runbook.parse(text).problems == ("step 1 appears twice",)
    assert "no '## Steps' section" in runbook.parse("## Owner\n\nkenji\n").problems[0]


def test_a_comment_in_the_runbook_is_ignored():
    text = "## Owner\n<!-- one person -->\nkenji\n\n## Steps\n\n### Step 2. A\n\n- topic: health\n<!-- - run: no -->\n- run: uv run python -m app.incident status\n"
    rb = runbook.parse(text)
    assert rb.owner == "kenji" and rb.steps[0].run == "uv run python -m app.incident status"


def test_every_command_in_the_permission_table_is_a_module_and_a_command_the_application_has():
    for key in perms.COMMANDS:
        module, sub = key.split(" ")
        spec = importlib.util.find_spec(module + ".__main__")
        assert spec is not None and spec.origin, key
        assert sub in Path(spec.origin).read_text(encoding="utf-8"), key


def test_lookup_reads_the_line_the_way_a_shell_would_and_knows_the_prefixes():
    assert perms.lookup("uv run python -m app.ai switch GENERATION_ENABLED off").key == "app.ai switch"
    assert perms.lookup("python3 -m app.incident status").key == "app.incident status"
    assert perms.lookup("make m21-app") is None and perms.lookup("uv run python -m app.observe summary") is None
    assert perms.lookup('uv run python -m app.handover revoke joel --reason "left') is None   # a quote that never closes


def test_a_path_on_another_machine_is_found_only_when_a_word_starts_with_a_slash_or_a_tilde():
    assert perms.other_machine_path("uv run python -m app.connector sync --state /home/dmitri/s.json") == "/home/dmitri/s.json"
    assert perms.other_machine_path("uv run python -m app.connector sync") is None


def test_the_vendor_engineer_may_run_whatever_the_administrator_may():
    for key, roles in perms.COMMANDS.items():
        if "admin" in roles:
            assert perms.VENDOR_ROLE in roles, key


def test_a_grant_covers_exactly_its_command_and_arguments():
    grant = perms.Grant("kenji", "app.release traffic --as tomas", "farah", "reason")
    same = perms.lookup("uv run python -m app.release traffic --as tomas")
    other = perms.lookup("uv run python -m app.release traffic --as meera")
    assert perms.may_run("admin", same, (grant,)) and not perms.may_run("admin", other, (grant,)) and not perms.may_run("admin", same)


def test_a_grant_file_accepts_one_exact_command_and_says_why_it_refuses_the_rest():
    text = """
[[grant]]
user = "kenji"
command = "app.release traffic --as tomas"
approved_by = "farah"
reason = "reads only"

[[grant]]
user = "kenji"
command = "app.release *"
approved_by = "farah"
reason = "everything"

[[grant]]
user = "kenji"
command = "app.release gate"
approved_by = "kenji"
reason = "approves itself"

[[grant]]
user = "kenji"
command = "app.release gate"
approved_by = "dmitri"
reason = "approved by the vendor"

[[grant]]
user = "kenji"
command = "app.release gate"
approved_by = "farah"
"""
    good, problems = perms.load_grants(text)
    assert [g.command for g in good] == ["app.release traffic --as tomas"]
    assert len(problems) == 4 and "exact command" in problems[0] and "other than kenji" in problems[1] and "Corvane person" in problems[2] and "missing reason" in problems[3]
    assert perms.load_grants("not toml [")[1][0].startswith("the grants file cannot be read")
