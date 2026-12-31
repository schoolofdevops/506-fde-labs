"""Module 25: the check script, the restore points, the two app trees, the reference files, customer pack three's new message, rules and document kinds, and the kit files.

Offline, nothing started. Plain test functions: `tmp_path` is the fixture pytest gives them.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from fieldkit import docs

ROOT = Path(__file__).resolve().parent.parent
M25 = ROOT.parent / "m25"
M24 = ROOT.parent / "m24"
PACK = ROOT / "packs" / "purchasing"
REF = M25 / "solution" / "deliverables" / "purchasing"
CHANGED = {"README.md"}   # module 24 files module 25 edits
ADDED = {"exercise/__init__.py", "exercise/__main__.py", "exercise/answer.py", "exercise/orders.py",
         "interview/__init__.py", "interview/__main__.py", "interview/text.py", "interview/timer.py", "interview/explain.py", "interview/plan.py",
         "interview/roleplay.py", "interview/design.py",
         "tests/test_exercise_orders.py", "tests/test_interview_timer.py", "tests/test_interview_explain.py", "tests/test_interview_plan.py",
         "tests/test_interview_roleplay.py", "tests/test_interview_design.py", "tests/test_interview_cli.py"}
DOCS = {"test-explanation": "test-explanation.md", "plan-30-60-90": "plan-30-60-90.md", "discovery-readback": "discovery-readback.md", "design-review": "design-review.md"}


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.name != ".env"}


def script(*args, cwd=ROOT):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"]}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m25.py"), *args], capture_output=True, text=True, env=env, cwd=cwd)


def reference_root(base: Path, tree: str = "solution") -> Path:
    """A working folder with the reference app, the pack and the reference documents (and the reference test of your own)."""
    shutil.copytree(M25 / tree / "app", base / "app", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(PACK, base / "packs" / "purchasing")
    shutil.copytree(REF, base / "deliverables" / "purchasing")
    return base


# --- the check script ----------------------------------------------------------------------------------------

def test_the_check_with_bad_arguments_is_exit_2():
    p = script("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1] == "SKIP m25-interview: use core, optional or refusals"


def test_the_check_without_an_app_in_the_root_is_exit_2(tmp_path):
    p = script("core", "--root", str(tmp_path))
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m25-interview: there is no app/interview in ")


def test_the_refusals_check_passes_on_the_reference_files(tmp_path):
    reference_root(tmp_path)
    p = script("refusals", "--root", str(tmp_path))
    assert p.returncode == 0 and p.stdout.strip().splitlines()[-1] == "PASS m25-refusals", p.stdout


def test_the_optional_check_passes_after_five_questions_asked_with_the_kits_own_command(tmp_path):
    reference_root(tmp_path)
    assert script("seed-log", "--root", str(tmp_path)).returncode == 0
    p = script("optional", "--root", str(tmp_path))
    assert p.returncode == 0 and p.stdout.strip().splitlines()[-1] == "PASS m25-optional", p.stdout


def test_the_timer_part_asks_for_a_start_and_a_stop_and_never_for_a_time(tmp_path):
    reference_root(tmp_path)
    (tmp_path / "var").mkdir()
    f = tmp_path / "var" / "interview-timer.json"
    for record, expect in (({"start": "2026-12-14T09:00:00Z", "stop": "2026-12-14T19:00:00Z"}, "PASS m25-timer"),
                           ({"start": "2026-12-14T09:00:00Z"}, "FAIL m25-timer: the clock was started and never stopped"),
                           ({"start": "2026-12-14T09:00:00Z", "stop": "2026-12-14T08:00:00Z"}, "FAIL m25-timer: the stop is earlier than the start")):
        f.write_text(json.dumps(record), encoding="utf-8")
        out = script("core", "--root", str(tmp_path)).stdout
        assert any(line.startswith(expect) for line in out.splitlines()), (record, out)


# --- the two app trees ---------------------------------------------------------------------------------------

def test_the_start_and_solution_apps_differ_in_exactly_the_reader_and_the_learners_test():
    start, solution = files(M25 / "start" / "app"), files(M25 / "solution" / "app")
    assert set(solution) - set(start) == {"tests/test_exercise_mine.py"} and set(start) - set(solution) == set()
    assert {n for n in start if start[n] != solution[n]} == {"exercise/orders.py"}


def test_both_apps_keep_every_module_24_file_except_the_one_this_module_edits():
    base = files(M24 / "solution" / "app")
    for tree in ("start", "solution"):
        mine = files(M25 / tree / "app")
        for name, data in base.items():
            assert name in mine, name
            if name not in CHANGED:
                assert mine[name] == data, (tree, name)
        assert set(mine) - set(base) == ADDED | ({"tests/test_exercise_mine.py"} if tree == "solution" else set()), tree


def test_no_file_of_the_module_holds_an_env_file_or_a_cache():
    for p in M25.rglob("*"):
        assert p.name != ".env" and "__pycache__" not in p.parts and ".git" not in p.parts, p


def test_the_starting_reader_fails_exactly_the_two_tests_of_the_lab_and_the_reference_reader_fails_none(tmp_path):
    for tree, expected in (("start", ["test_four_orders_are_expedited", "test_the_rush_list_names_the_four_flagged_orders"]), ("solution", [])):
        root = tmp_path / tree
        root.mkdir()
        shutil.copytree(M25 / tree / "app", root / "app", ignore=shutil.ignore_patterns("__pycache__"))
        env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1"}
        p = subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / "check_m25.py"), "plain", str(root / "app" / "tests" / "test_exercise_orders.py")],
                           capture_output=True, text=True, env=env, cwd=root)
        results = json.loads(p.stdout.strip().splitlines()[-1])
        assert len(results) == 6 and [r["name"] for r in results if r["status"] != "pass"] == expected, (tree, results)


# --- the reference files -------------------------------------------------------------------------------------

def test_the_reference_documents_pass_their_document_checks_and_their_rules(tmp_path):
    reference_root(tmp_path)
    for kind, name in DOCS.items():
        assert docs.check_text(docs.load_spec("purchasing", kind), (REF / name).read_text(encoding="utf-8")).ok, kind
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "PYTHONPATH": f"{tmp_path}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1", "FDE_LAB_ROOT": str(tmp_path)}
    for command, last in (("explain", "PASS interview-explain: 5 of 5 rules met"), ("plan", "PASS interview-plan: 5 of 5 rules met"),
                          ("design", "PASS interview-design: 4 of 4 rules met")):
        p = subprocess.run([sys.executable, "-B", "-m", "app.interview", command], capture_output=True, text=True, env=env, cwd=tmp_path)
        assert p.returncode == 0 and p.stdout.strip().splitlines()[-1] == last, (command, p.stdout)


def test_the_fixed_reader_gives_the_right_flag_for_the_four_values_and_refuses_anything_else():
    text = (M25 / "solution" / "app" / "exercise" / "orders.py").read_text(encoding="utf-8")
    assert "def read_flag(value) -> bool:" in text and "raise ValueError" in text
    assert "bool(record" not in text and "bool(record" in (M25 / "start" / "app" / "exercise" / "orders.py").read_text(encoding="utf-8")


# --- customer pack three -------------------------------------------------------------------------------------

def test_the_interview_message_names_the_four_formats_and_what_the_clock_is_for():
    text = (PACK / "messages" / "interview.md").read_text(encoding="utf-8")
    for phrase in ("a discovery role-play, a timed integration exercise, a system design review and a round of questions from an executive",
                   "Today is the timed exercise", "work alone", "the clock is for you", "It never fails you", "first ninety days"):
        assert phrase in text, phrase
    assert text.rstrip().endswith("(All names, parts and figures in this pack are synthetic.)")
    for word in ("rung", "spine", "shape"):
        assert word not in text.lower().split(), word


def test_the_rules_file_has_what_the_rules_read():
    r = json.loads((PACK / "docs" / "interview.rules.json").read_text(encoding="utf-8"))
    assert r["timer"]["target_minutes"] == 15 and len(r["explain"]["sections"]) == 4 and r["explain"]["max_words"] == 250
    assert len(r["explain"]["failing_tests"]) == 2 and [p["number"] for p in r["plan"]["periods"]] == [30, 60, 90]
    assert r["roleplay"]["min_questions"] == 5 and r["design"]["min_words"] == 30 and len(r["design"]["sections"]) == 4
    assert [v for _, v in r["exercise"]["probes"]] == [True, False, True, False]


def test_every_document_kind_has_a_spec_and_the_two_with_line_fields_or_comments_have_a_template():
    for kind in DOCS:
        assert (PACK / "docs" / f"{kind}.spec.json").is_file(), kind
        assert json.loads((PACK / "docs" / f"{kind}.spec.json").read_text(encoding="utf-8"))["kind"] == kind
    for kind in ("test-explanation", "plan-30-60-90"):
        assert (PACK / "docs" / f"{kind}.template.md").is_file(), kind


def test_a_fresh_document_from_each_template_is_refused_by_its_document_check():
    for kind in ("test-explanation", "plan-30-60-90"):
        assert not docs.check_text(docs.load_spec("purchasing", kind), (PACK / "docs" / f"{kind}.template.md").read_text(encoding="utf-8")).ok, kind


# --- the kit files -------------------------------------------------------------------------------------------

def test_the_makefile_has_the_four_module_25_targets_and_restore_keeps_case_study_and_the_module_23_files():
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in ("restore-m25:", "restore-m25-solution:", "m25-test:", "m25-check:"):
        assert target in text, target
    restore = text.split("restore-m25:")[1].split("restore-m25-solution:")[0]
    assert "cp -R ../m25/start/app app" in restore and "var/interview-timer.json" in restore and "var/roleplay.json" in restore
    for name in DOCS.values():
        assert f"deliverables/purchasing/{name}" in restore, name
    assert "rm -rf case-study" not in restore and "rm -rf deliverables" not in restore and "interview-log" not in restore
    assert "scripts/check_m25.py core" in text.split("m25-check:")[1]
    assert "test_exercise_orders.py" in text.split("m25-test:")[1].split("m25-check:")[0]


def test_the_run_scripts_parse_and_the_check_lists_match_the_page_plan():
    for sh in ("run_check.sh", "services.sh", "tools/cloud_run.sh"):
        assert subprocess.run(["bash", "-n", str(M25 / sh)], capture_output=True).returncode == 0, sh
    core = json.loads((M25 / "checks.json").read_text(encoding="utf-8"))["checks"]
    optional = json.loads((M25 / "optional.checks.json").read_text(encoding="utf-8"))["checks"]
    assert (len(core), len(optional)) == (11, 2) and all(c.get("hint") for c in core + optional)
