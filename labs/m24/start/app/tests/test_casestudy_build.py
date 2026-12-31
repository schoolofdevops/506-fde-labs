"""Module 24, test first: the builder that assembles the case study repository, and the reproduction script it writes into it.

No service. The seeded data comes from the practice ERP's seed file (module 23). The engagement files are small copies of the module 23 reference files,
written here so the test does not depend on where your own files are. git runs on a temp folder with a throwaway identity.
"""
import os
import subprocess
import sys

from app.casestudy import build, rules, sources
from mocks.erp import seed

ACCEPTANCE = """# Acceptance test

## Decision to improve
The weekly reorder: which parts to order, how many, and whether to pay to rush one.

## Measure
Stockout item-days: a part with a warehouse count of zero on a day.

## Pass condition
On the same 28 days, stockout item-days fall from 17 to at most 8, and expedited purchase orders do not rise above today's count.

## Unit of measure
Every quantity is counted in pieces (each), the way the warehouse counts. A case is converted with the pack size, for example 1 case = 12 pieces.

## Budget limit
400,000 rupees a week. Above it the director signs.
"""

PLAN = """# Twelve-hour plan

## Hours against tasks

| Hours | Block | Task | Planned |
|---|---|---|---|
| 1-2 | Interview | Interview the buyer and agree the test | 2 |

## Reused component
The reader and the profile file of the Corvane connector, with the contract tests run for the new source.

## Where reuse stops
The canonical record carries no quantity and no unit, so cases and pieces never meet inside the connector.
"""

SECRET = "SECRET-TOKEN-FOR-THE-TEST-0123456789"


PROFILE = '''# The profile of the third source: Marlow Pumps' ERP (practice service on port 8612), the list of purchase orders.
name = "erp"

[request]
list_path = "/purchase-orders"
items_key = "items"
next_key = "next_cursor"
cursor_param = "cursor"
limit_param = "limit"
since_param = ""
auth = "bearer"
page_size = 25
base_url_env = "ERP_BASE_URL"
base_url_default = "http://127.0.0.1:8612"
token_env = "ERP_API_TOKEN"

[retry]
max_retries = 3
backoff_seconds = 0.5
wait_cap_seconds = 10.0

[record]
id_field = "po_id"
id_pattern = '^PO-\\d{5}$'
title_field = "item_id"
status_field = "status"
time_field = "updated_at"
created_field = ""
time_format = "iso_offset"
kind_field = "supplier"
account_field = ""
required = ["po_id", "item_id", "supplier", "status", "qty", "unit", "promised_date", "updated_at"]
compare = ["item_id", "supplier", "status", "qty", "unit", "promised_date", "expedited"]
statuses = ["open", "partially_received", "received", "cancelled"]
'''


def profile_text() -> str:
    return PROFILE


def working_folder(base, *, with_log=False, with_secrets=False):
    d = base / "work" / "deliverables" / "purchasing"
    (d / "profiles").mkdir(parents=True)
    (d / "acceptance-test.md").write_text(ACCEPTANCE, encoding="utf-8")
    (d / "plan-12h.md").write_text(PLAN, encoding="utf-8")
    (d / "profiles" / "erp.toml").write_text(profile_text(), encoding="utf-8")
    if with_log:
        (d / "interview-log.md").write_text("# Interview log\n\nQ: What unit do you count in?\nA: Cases.\n", encoding="utf-8")
    if with_secrets:
        for name in (".env", "app/.env", "deliverables/purchasing/.env", "deliverables/purchasing/credentials.json", "deliverables/purchasing/deploy.pem"):
            f = base / "work" / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(SECRET + "\n", encoding="utf-8")
    return base / "work"


def built(base, **kw):
    work = working_folder(base, **kw)
    repo = work / "case-study"
    build.build(work, repo)
    return work, repo


def run_repro(repo, cwd):
    return subprocess.run([sys.executable, "-B", str(repo / "reproduce.py")], cwd=cwd, capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"], "HOME": str(cwd), "PYTHONDONTWRITEBYTECODE": "1"})


def git(*args, cwd, home):
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    p = subprocess.run(["git", "-c", "user.name=Test Author", "-c", "user.email=author@example.test", *args], cwd=cwd, capture_output=True, text=True, env=env)
    assert p.returncode == 0, (args, p.stdout, p.stderr)
    return p.stdout


# what the builder writes, by name: the commits below name their paths and never stage everything. `data` is named only once the starter .gitignore line that hides it is gone.
BUILT = ("README.md", "decisions.md", "outcomes.csv", "assumptions.json", "reproduce.py", ".gitignore", "evidence")


def test_the_build_writes_these_files_and_no_others(tmp_path):
    work, repo = built(tmp_path)
    files = sorted(p.relative_to(repo).as_posix() for p in repo.rglob("*") if p.is_file())
    assert files == [".gitignore", "README.md", "assumptions.json", "data/purchase_orders.csv", "data/warehouse_counts.csv", "decisions.md",
                     "evidence/acceptance-test.md", "evidence/erp-profile.toml", "evidence/limits.txt", "evidence/plan-12h.md", "outcomes.csv", "reproduce.py"]


def test_the_interview_log_is_taken_when_it_is_there(tmp_path):
    work, repo = built(tmp_path, with_log=True)
    assert (repo / "evidence" / "interview-log.md").read_text(encoding="utf-8").startswith("# Interview log")


def test_a_built_repository_misses_exactly_the_two_rules_that_wait_for_you(tmp_path):
    work, repo = built(tmp_path)
    results = {r.id: r for r in rules.check(rules.read_repo(repo), rules.load())}
    assert sorted(i for i, r in results.items() if not r.ok) == ["decisions", "story"], {i: r.why for i, r in results.items() if not r.ok}
    assert "Background" in results["story"].why and "Outcomes" in results["story"].why and "Limits" in results["story"].why
    assert "Customer" not in results["story"].why and "Problem" not in results["story"].why
    assert all(k in results["decisions"].why for k in ("D1", "D2", "D3", "D4"))


def test_the_data_files_are_the_seed_and_the_outcomes_are_counted_and_simulated(tmp_path):
    work, repo = built(tmp_path)
    lines = (repo / "data" / "warehouse_counts.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "snapshot_id,item_id,date,on_hand" and len(lines) == 1 + len(seed.snapshots())
    assert len((repo / "data" / "purchase_orders.csv").read_text(encoding="utf-8").splitlines()) == 1 + len(seed.purchase_orders())
    assert (repo / "outcomes.csv").read_text(encoding="utf-8").splitlines() == [
        "measure,before,after,target,basis,assumption",
        "stockout item-days,17,7,8,simulated,earlier_flag_share_percent = 60",
        "expedited purchase orders,4,2,-,simulated,earlier_flag_share_percent = 60"]
    assert '"earlier_flag_share_percent": 60' in (repo / "assumptions.json").read_text(encoding="utf-8")


def test_the_decision_log_starts_from_your_files_and_leaves_the_reasons_to_you(tmp_path):
    work, repo = built(tmp_path)
    text = (repo / "decisions.md").read_text(encoding="utf-8")
    assert "Decision: The weekly reorder: which parts to order, how many, and whether to pay to rush one." in text
    assert "Decision: Every quantity is counted in pieces (each), the way the warehouse counts." in text
    assert "The reader and the profile file of the Corvane connector, with the contract tests run for the new source." in text
    assert "The canonical record carries no quantity and no unit, so cases and pieces never meet inside the connector." in text
    assert text.count("Why: <!--") == 4 and text.count("Evidence: evidence/") == 4


def test_the_limits_file_is_counted_from_the_profile_and_the_seeded_orders(tmp_path):
    work, repo = built(tmp_path)
    text = (repo / "evidence" / "limits.txt").read_text(encoding="utf-8")
    assert "Reuse stops here: 4 of 9 fields of an ERP record do not reach the canonical record: qty, unit, promised_date, expedited" in text
    assert "field of an ERP record" in text and text.endswith("\n") and all(l == l.rstrip() for l in text.splitlines())
    assert "/Users/" not in text and "/home/" not in text and "/tmp" not in text


def test_the_builder_never_copies_a_secret_and_never_writes_one_by_name(tmp_path):
    work, repo = built(tmp_path, with_secrets=True)
    assert sources.secret_names_in(repo) == []
    for p in repo.rglob("*"):
        if p.is_file():
            assert SECRET not in p.read_text(encoding="utf-8", errors="replace"), p
    assert sorted(sources.refused_found(work)) == [".env", "app/.env", "deliverables/purchasing/.env", "deliverables/purchasing/credentials.json", "deliverables/purchasing/deploy.pem"]


def test_the_builder_refuses_a_missing_file_and_an_existing_folder_and_says_what_to_do(tmp_path):
    work = working_folder(tmp_path)
    (work / "deliverables" / "purchasing" / "plan-12h.md").unlink()
    try:
        build.build(work, work / "case-study")
    except build.BuildError as e:
        assert "plan-12h.md" in str(e) and "make restore-m24" in str(e)
    else:
        raise AssertionError("a missing engagement file was accepted")
    assert not (work / "case-study").exists()
    (work / "deliverables" / "purchasing" / "plan-12h.md").write_text(PLAN, encoding="utf-8")
    (work / "case-study").mkdir()
    try:
        build.build(work, work / "case-study")
    except build.BuildError as e:
        assert "already exists" in str(e) and "rm -rf" in str(e)
    else:
        raise AssertionError("an existing folder was overwritten")


def test_reproduce_passes_from_any_folder_and_prints_no_path_of_its_own(tmp_path):
    work, repo = built(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    p = run_repro(repo, elsewhere)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "PASS reproduce: 2 of 2 outcomes match the data (the after figures are simulated)" in p.stdout
    assert "counted 17, simulated 7" in p.stdout and "counted 4, simulated 2" in p.stdout
    assert str(tmp_path) not in p.stdout + p.stderr and "Traceback" not in p.stderr


def test_reproduce_names_the_missing_file_and_the_command_that_finds_the_reason(tmp_path):
    work, repo = built(tmp_path)
    (repo / "data" / "warehouse_counts.csv").unlink()
    p = run_repro(repo, tmp_path)
    assert p.returncode == 1
    assert "FAIL reproduce: data/warehouse_counts.csv is not in this clone." in p.stdout
    assert "git check-ignore -v data/warehouse_counts.csv" in p.stdout


def test_reproduce_fails_when_a_figure_in_the_outcomes_file_is_not_what_the_data_gives(tmp_path):
    work, repo = built(tmp_path)
    f = repo / "outcomes.csv"
    f.write_text(f.read_text(encoding="utf-8").replace("stockout item-days,17,7", "stockout item-days,13,5"), encoding="utf-8")
    p = run_repro(repo, tmp_path)
    assert p.returncode == 1 and "FAIL reproduce: stockout item-days: outcomes.csv says before 13, the data gives 17" in p.stdout


def test_the_starter_gitignore_keeps_secrets_out_and_also_keeps_the_data_out(tmp_path):
    work, repo = built(tmp_path)
    lines = [l.strip() for l in (repo / ".gitignore").read_text(encoding="utf-8").splitlines()]
    assert ".env" in lines and ".env.*" in lines and "data/" in lines


def test_a_clone_of_the_first_commit_cannot_reproduce_and_a_clone_after_the_fix_can(tmp_path):
    work, repo = built(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    git("init", "-q", "-b", "main", cwd=repo, home=home)
    git("add", *BUILT, cwd=repo, home=home)
    git("commit", "-q", "-m", "first", cwd=repo, home=home)
    assert "data/purchase_orders.csv" not in git("ls-files", cwd=repo, home=home).splitlines()
    first = tmp_path / "clone-one"
    git("clone", "-q", str(repo), str(first), cwd=tmp_path, home=home)
    p = run_repro(first, tmp_path)
    assert p.returncode == 1 and "data/warehouse_counts.csv is not in this clone" in p.stdout
    assert git("check-ignore", "-v", "data/warehouse_counts.csv", cwd=repo, home=home).startswith(".gitignore:")
    text = (repo / ".gitignore").read_text(encoding="utf-8")
    (repo / ".gitignore").write_text("\n".join(l for l in text.splitlines() if "data" not in l.lower()) + "\n", encoding="utf-8")
    git("add", *BUILT, "data", cwd=repo, home=home)
    git("commit", "-q", "-m", "second", cwd=repo, home=home)
    second = tmp_path / "clone-two"
    git("clone", "-q", str(repo), str(second), cwd=tmp_path, home=home)
    p = run_repro(second, tmp_path)
    assert p.returncode == 0 and "PASS reproduce: 2 of 2" in p.stdout, p.stdout
