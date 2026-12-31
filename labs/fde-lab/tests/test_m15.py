"""Module 15: the check script, the restore points, the starting gap and the kit files. Offline, nothing started."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M15 = ROOT.parent / "m15"
M14 = ROOT.parent / "m14"
M12 = ROOT.parent / "m12"
CHANGED = {"main.py", "settings.py"}   # module 14 files module 15 edits
ADDED = {"release/__init__.py", "release/__main__.py", "release/fingerprint.py", "release/gate.py", "release/rules.py", "release/schema.sql",
         "release/shadow.py", "release/state.py", "release/traffic.py",
         "tests/test_release_rules.py", "tests/test_release_state.py", "tests/test_release_page.py", "tests/test_release_gate.py",
         "tests/test_release_shadow.py"}


def probe(code: str, package_root: Path):
    full = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.dont_write_bytecode = True\n" + code)
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m15.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m15-release:") and "make m15-mocks" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m15-release")


def test_the_start_and_solution_apps_differ_only_in_the_one_file_the_learner_edits():
    a, b = files(M15 / "start" / "app"), files(M15 / "solution" / "app")
    assert set(a) == set(b)
    assert sorted(k for k in a if a[k] != b[k]) == ["release/rules.py"]


def test_the_release_folder_is_the_same_in_both_trees_and_holds_the_ci_script_and_an_example_workflow():
    a, b = files(M15 / "start" / "release"), files(M15 / "solution" / "release")
    assert a == b and set(a) == {"ci.sh", "ci.yml", "README.md"}
    assert b"secrets." not in a["ci.yml"] and b"release/ci.sh" in a["ci.yml"]


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_both_apps_keep_every_module_14_file_except_the_ones_this_module_edits(tree):
    base, mine = files(M14 / "solution" / "app"), files(M15 / tree / "app")
    for name, data in base.items():
        assert name in mine, name
        if name not in CHANGED:
            assert mine[name] == data, (tree, name)
    assert set(mine) - set(base) == ADDED


def test_the_starting_rules_show_the_new_version_to_everyone_and_never_roll_back_and_the_reference_does_not():
    code = ("from app.release import rules\n"
            "slow = [{'elapsed_ms': 9000, 'reason': '', 'decision': 'draft'}] * 10\n"
            "print(json.dumps({'replay': rules.exposure('replay', 'tomas', frozenset()), 'shadow': rules.exposure('shadow', 'tomas', frozenset()),\n"
            " 'outsider': rules.exposure('opt_in', 'anjali', frozenset({'tomas'})), 'member': rules.exposure('opt_in', 'tomas', frozenset({'tomas'})),\n"
            " 'slow': rules.rollback_reason(slow)}))")
    assert probe(code, M15 / "start") == {"replay": "show", "shadow": "show", "outsider": "show", "member": "show", "slow": None}
    got = probe(code, M15 / "solution")
    assert (got["replay"], got["shadow"], got["outsider"], got["member"]) == ("none", "shadow", "none", "show")
    assert "p95" in got["slow"]


def test_the_limits_are_numbers_a_reviewer_can_find_in_the_rules_file():
    code = "from app.release import rules\nprint(json.dumps([rules.P95_LIMIT_MS, rules.NO_ANSWER_LIMIT, rules.MIN_RUNS, list(rules.STAGES)]))"
    assert probe(code, M15 / "solution") == [2500, 0.25, 5, ["replay", "shadow", "opt_in", "general"]]


def test_the_stages_are_the_four_of_the_contract():
    schema = (M15 / "solution" / "app" / "release" / "schema.sql").read_text()
    for stage in ("replay", "shadow", "opt_in", "general"):
        assert f"'{stage}'" in schema


def test_every_labelled_dev_ticket_but_the_one_with_no_recording_has_a_recorded_answer():
    dev = [json.loads(l)["ticket_id"] for l in (M12 / "solution" / "work" / "dev" / "v1" / "cases.jsonl").read_text().splitlines() if l.strip()]
    recorded = {json.loads(p.read_text())["ticket_id"] for p in (ROOT / "recordings").rglob("*.json")}
    assert len(dev) == 7 and sorted(t for t in dev if t not in recorded) == ["TKT-44010"]


def test_the_restore_target_copies_the_dev_and_regression_sets_and_never_the_held_out_set():
    text = (ROOT / "Makefile").read_text()
    block = "\n".join(text.split("restore-m15:")[1].split("restore-m15-solution:")[0].splitlines())
    assert "../m12/solution/work/dev" in block and "../m12/solution/work/regression" in block and "work/test" not in block


def test_the_page_target_turns_release_control_on():
    text = (ROOT / "Makefile").read_text()
    assert "RELEASE_CONTROL=on uv run uvicorn app.main:app" in text.split("m15-app:")[1].split("m15-test:")[0]


def test_no_model_name_appears_in_the_module_15_files():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    for base in (M15, ROOT / "packs" / "support" / "messages" / "staged-release.md"):
        for p in ([base] if base.is_file() else base.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".json", ".jsonl", ".md", ".html", ".sql", ".example", ".sh", ".yml"):
                assert not any(n in p.read_text().lower() for n in names), p


def test_the_message_that_opens_the_lab_asks_for_the_three_things():
    text = (ROOT / "packs" / "support" / "messages" / "staged-release.md").read_text()
    for part in ("tests, and the evaluation", "beside the current page", "Tomas alone", "take it back", "evidence panel", "sandbox", "synthetic"):
        assert part in text


@pytest.mark.parametrize("target", ["restore-m15:", "restore-m15-solution:", "m15-mocks:", "m15-migrate:", "m15-app:", "m15-test:", "m15-check:"])
def test_the_makefile_has_the_target(target):
    assert any(l.startswith(target) for l in (ROOT / "Makefile").read_text().splitlines())


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_the_gate_runs_pytest_with_one_q_whatever_the_folder_configures(tree):
    """prove-r2: the lab folder's pytest config adds -q, so a second -q printed no summary line and the gate reported a failed test by its FAILED line."""
    src = (M15 / tree / "app" / "release" / "gate.py").read_text()
    assert '"addopts=-q"' in src and '"-q",' not in src


@pytest.mark.parametrize("module", ["m13", "m14", "m15"])
@pytest.mark.parametrize("tree", ["start", "solution"])
def test_the_lab_headers_are_named_in_identity_py_only(module, tree):
    """prove-r2: app/tests/test_identity.py fails when any other app file spells out the header names (review/__init__.py did)."""
    app = ROOT.parent / module / tree / "app"
    readers = [p.relative_to(app).as_posix() for p in app.rglob("*.py") if "tests" not in p.parts and "X-Lab" in p.read_text()]
    assert readers == ["identity.py"]
