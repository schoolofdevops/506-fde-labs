"""Module 24: the check script, the restore points, the reference files, customer pack three's new message and rules, and the kit files. Offline, nothing started."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
M24 = ROOT.parent / "m24"
M23 = ROOT.parent / "m23"
PACK = ROOT / "packs" / "purchasing"
REF = M24 / "solution" / "case-study"
ENGAGEMENT = M23 / "solution" / "deliverables"
CHANGED = {"README.md"}   # module 23 files module 24 edits
ADDED = {"casestudy/__init__.py", "casestudy/__main__.py", "casestudy/sources.py", "casestudy/figures.py", "casestudy/rules.py", "casestudy/build.py",
         "casestudy/story.py", "casestudy/readme.template.md", "casestudy/gitignore.template", "casestudy/reproduce.template.py",
         "tests/test_casestudy_sources.py", "tests/test_casestudy_figures.py", "tests/test_casestudy_rules.py", "tests/test_casestudy_build.py",
         "tests/test_casestudy_story.py", "tests/test_casestudy_cli.py"}


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.name != ".env"}


def env_for(tree: Path, lab: Path = ROOT) -> dict:
    return {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "PYTHONPATH": f"{tree}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1", "FDE_LAB_ROOT": str(lab)}


def casestudy(*args, cwd, tree=M24 / "solution"):
    return subprocess.run([sys.executable, "-m", "app.casestudy", *args], cwd=cwd, env=env_for(tree), capture_output=True, text=True)


def reference_repo(base: Path) -> Path:
    """A working folder with the module 23 reference files and a case-study built from them with the reference reasons and sections laid over it."""
    shutil.copytree(ENGAGEMENT, base / "deliverables")
    p = casestudy("build", cwd=base)
    assert p.returncode == 0, p.stdout + p.stderr
    for name in ("README.md", "decisions.md", ".gitignore", "demo.md", "stories.md"):
        shutil.copyfile(REF / name, base / "case-study" / name)
    return base


def run_check(*args, root=None):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"]}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m24.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


# --- the check script ----------------------------------------------------------------------------------------

def test_the_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1] == "SKIP m24-casestudy: use core, optional or refusals"


def test_the_check_without_an_app_in_the_root_is_exit_2(tmp_path):
    p = run_check("core", "--root", str(tmp_path))
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m24-casestudy: there is no app/casestudy in ")


def test_the_refusals_check_passes_on_the_reference_files(tmp_path):
    shutil.copytree(M24 / "solution" / "app", tmp_path / "app")
    shutil.copytree(PACK, tmp_path / "packs" / "purchasing")
    reference_repo(tmp_path)
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m24.py"), "refusals", "--root", str(tmp_path)], capture_output=True, text=True,
                       env={"HOME": str(Path.home()), "PATH": os.environ["PATH"]}, cwd=ROOT)
    assert p.returncode == 0 and p.stdout.strip().splitlines()[-1] == "PASS m24-refusals", p.stdout


# --- the two app trees ---------------------------------------------------------------------------------------

def test_the_start_and_solution_apps_are_identical_because_the_learner_writes_no_code():
    assert files(M24 / "start" / "app") == files(M24 / "solution" / "app")


def test_both_apps_keep_every_module_23_file_except_the_one_this_module_edits():
    base = files(M23 / "solution" / "app")
    for tree in ("start", "solution"):
        mine = files(M24 / tree / "app")
        for name, data in base.items():
            assert name in mine, name
            if name not in CHANGED:
                assert mine[name] == data, (tree, name)
        assert set(mine) - set(base) == ADDED, tree


def test_no_file_of_the_module_holds_an_env_file_or_a_cache():
    for p in M24.rglob("*"):
        assert p.name != ".env" and "__pycache__" not in p.parts and ".git" not in p.parts, p


# --- the reference files -------------------------------------------------------------------------------------

def test_the_reference_files_meet_all_eight_rules_the_five_demo_rules_and_the_eight_story_rules(tmp_path):
    reference_repo(tmp_path)
    for command, last in (("check", "PASS casestudy-check: 8 of 8 rules met"), ("demo", "PASS casestudy-demo: 5 of 5 rules met"),
                          ("stories", "PASS casestudy-stories: 8 of 8 rules met")):
        p = casestudy(command, cwd=tmp_path)
        assert p.returncode == 0 and p.stdout.strip().splitlines()[-1] == last, (command, p.stdout)


def test_a_repository_built_from_the_reference_files_and_not_edited_misses_exactly_two_rules(tmp_path):
    shutil.copytree(ENGAGEMENT, tmp_path / "deliverables")
    assert casestudy("build", cwd=tmp_path).returncode == 0
    p = casestudy("check", cwd=tmp_path)
    assert p.returncode == 1 and p.stdout.strip().splitlines()[-1] == "FAIL casestudy-check: 2 of 8 rules not met"
    assert [l.split()[0] for l in p.stdout.splitlines() if "  not met  " in l] == ["story", "decisions"]


def test_the_reference_gitignore_is_the_builders_gitignore_without_the_data_lines():
    builder = (M24 / "solution" / "app" / "casestudy" / "gitignore.template").read_text(encoding="utf-8").splitlines()
    ref = (REF / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert builder[: len(ref)] == ref and builder[len(ref):] == ["", "# Data files are usually large and can be rebuilt, so keep them out", "data/"]


# --- customer pack three -------------------------------------------------------------------------------------

def test_the_portfolio_message_asks_for_three_things_and_publishes_nothing():
    text = (PACK / "messages" / "portfolio.md").read_text(encoding="utf-8")
    assert "First, a repository that a stranger can clone" in text and "Second, a decision log" in text and "Third, outcomes with labels" in text
    assert "Nothing is published for you" in text and text.rstrip().endswith("(All names, parts and figures in this pack are synthetic.)")
    for word in ("rung", "spine", "shape"):
        assert word not in text.lower().split(), word


def test_the_case_study_rules_file_has_what_the_rules_read():
    r = json.loads((PACK / "docs" / "case-study.rules.json").read_text(encoding="utf-8"))
    assert {"Marlow Pumps", "Quillstone", "Corvane Software"} <= set(r["synthetic_names"]) and r["assumption_percent"] == 60
    assert r["allowed_email_domains"] == ["example.test"] and len(r["required_files"]) == 11 and len(r["readme_sections"]) == 7
    assert r["demo"]["minutes"] * r["demo"]["words_per_minute"] == 480 and len(r["stories"]["names"]) == 3


# --- the kit files -------------------------------------------------------------------------------------------

def test_the_makefile_has_the_four_module_24_targets_and_restore_keeps_your_module_23_files():
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in ("restore-m24:", "restore-m24-solution:", "m24-test:", "m24-check:"):
        assert target in text, target
    restore = text.split("restore-m24:")[1].split("restore-m24-solution:")[0]
    assert "cp -R ../m24/start/app app" in restore and "rm -rf case-study case-study-clone" in restore
    assert "../m23/solution/deliverables/purchasing/" in restore and "[ -f " in restore and "rm -rf deliverables" not in restore
    assert "scripts/check_m24.py core" in text.split("m24-check:")[1]
    assert "test_casestudy_cli.py" in text.split("m24-test:")[1].split("m24-check:")[0]


def test_the_kit_gitignore_keeps_the_two_nested_repositories_out_of_the_labs_repository():
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "case-study/" in lines and "case-study-clone/" in lines and "deliverables/" in lines


def test_the_run_scripts_parse_and_the_check_lists_match_the_page_plan():
    for sh in ("run_check.sh", "services.sh", "tools/cloud_run.sh"):
        assert subprocess.run(["bash", "-n", str(M24 / sh)], capture_output=True).returncode == 0, sh
    core = json.loads((M24 / "checks.json").read_text(encoding="utf-8"))["checks"]
    optional = json.loads((M24 / "optional.checks.json").read_text(encoding="utf-8"))["checks"]
    assert (len(core), len(optional)) == (10, 2) and all(c.get("hint") for c in core + optional)
