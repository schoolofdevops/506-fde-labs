"""Module 19: the check script, the restore points, the starting gap, the seeded practice weeks and the kit files. Offline, nothing started."""
import csv
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M19 = ROOT.parent / "m19"
M18 = ROOT.parent / "m18"
CHANGED = {"README.md"}   # module 18 files module 19 edits
ADDED = {"metrics/__init__.py", "metrics/__main__.py", "metrics/rates.py", "metrics/report.py", "metrics/schema.sql", "metrics/store.py",
         "metrics/practice_cases.csv", "tests/test_metrics_rates.py", "tests/test_metrics_report.py", "tests/test_metrics_data.py"}
KINDS = ("adoption-report", "staged-comparison")


def probe(code: str, package_root: Path):
    full = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.dont_write_bytecode = True\n" + code)
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m19.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m19-metrics:") and "make m19-mocks" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m19-metrics")


def test_the_start_and_solution_apps_differ_only_in_the_one_file_the_learner_writes():
    a, b = files(M19 / "start" / "app"), files(M19 / "solution" / "app")
    assert set(a) == set(b)
    assert sorted(k for k in a if a[k] != b[k]) == ["metrics/rates.py"]


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_both_apps_keep_every_module_18_file_except_the_ones_this_module_edits(tree):
    base, mine = files(M18 / "solution" / "app"), files(M19 / tree / "app")
    for name, data in base.items():
        assert name in mine, name
        if name not in CHANGED:
            assert mine[name] == data, (tree, name)
    assert set(mine) - set(base) == ADDED


def test_the_starting_function_always_prints_a_percentage_and_the_reference_refuses_small_samples():
    code = ("from app.metrics import rates\n"
            "out = [rates.describe(3, 9), rates.describe(62, 140), rates.describe(1, 16)]\n"
            "try:\n    rates.describe(0, 0)\n    out.append('no error')\nexcept ZeroDivisionError:\n    out.append('ZeroDivisionError')\n"
            "print(json.dumps(out))")
    assert probe(code, M19 / "start") == ["3 of 9 (33.3%)", "62 of 140 (44.3%)", "1 of 16 (6.3%)", "ZeroDivisionError"]
    code = ("from app.metrics import rates\n"
            "print(json.dumps([rates.describe(3, 9), rates.describe(0, 0), rates.describe(62, 140), rates.describe(1, 16), rates.MIN_CASES]))")
    assert probe(code, M19 / "solution") == ["3 of 9 (under 10 cases: no percentage)", "0 of 0 (no cases)", "62 of 140 (44.3%)", "1 of 16 (6.3%)", 10]


@pytest.mark.parametrize("n,d,want", [(1, 16, "6.3%"), (1, 8, "12.5%"), (1, 3, "33.3%"), (2, 3, "66.7%"), (0, 7, "0.0%"), (7, 7, "100.0%"), (1, 1000, "0.1%")])
def test_the_percentage_helper_rounds_half_up_with_whole_numbers(n, d, want):
    code = f"from app.metrics import rates\nprint(json.dumps(rates.percent({n}, {d})))"
    assert probe(code, M19 / "solution") == want


def _rows():
    with (M19 / "solution" / "app" / "metrics" / "practice_cases.csv").open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_the_practice_file_is_what_the_generator_writes(tmp_path):
    out = tmp_path / "again.csv"
    subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / "gen_m19_practice.py"), str(out)], check=True)
    assert out.read_bytes() == (M19 / "solution" / "app" / "metrics" / "practice_cases.csv").read_bytes()
    assert out.read_bytes() == (M19 / "start" / "app" / "metrics" / "practice_cases.csv").read_bytes()


def test_the_practice_file_has_no_clock_value_and_no_real_names():
    text = (M19 / "solution" / "app" / "metrics" / "practice_cases.csv").read_text()
    assert not re.search(r"\d{4}-\d{2}-\d{2}|\d{2}:\d{2}|@", text)
    assert {r["case_id"][:2] for r in _rows()} == {"P-"}


def test_the_restore_target_copies_the_dev_and_regression_sets_and_never_the_held_out_set():
    text = (ROOT / "Makefile").read_text()
    block = text.split("restore-m19:")[1].split("restore-m19-solution:")[0]
    assert "../m12/solution/work/dev" in block and "../m12/solution/work/regression" in block and "work/test" not in block
    assert "../m19/start/app" in block and "var/traces.jsonl" in block
    for kind in KINDS:
        assert f"deliverables/support/{kind}.md" in block


def test_the_migrate_target_creates_the_tables_and_empties_the_trace_file_and_the_page_target_turns_release_control_on():
    text = (ROOT / "Makefile").read_text()
    migrate = text.split("m19-migrate:")[1].split("m19-app:")[0]
    for step in ("app.adoption migrate", "app.metrics migrate", "app.observe reset", "app.release migrate"):
        assert f"python -m {step}" in migrate
    assert "RELEASE_CONTROL=$${RELEASE_CONTROL:-on}" in text.split("m19-app:")[1].split("m19-test:")[0]
    assert "down -v" not in migrate


def test_no_model_name_appears_in_the_module_19_files():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    bases = [M19, ROOT / "packs" / "support" / "messages" / "metrics.md"]
    bases += [ROOT / "packs" / "support" / "docs" / f"{k}.spec.json" for k in KINDS]
    for base in bases:
        for p in ([base] if base.is_file() else base.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".json", ".jsonl", ".md", ".html", ".sql", ".example", ".sh", ".yml"):
                assert not any(n in p.read_text().lower() for n in names), p


def test_the_message_that_opens_the_lab_asks_for_the_three_things():
    text = (ROOT / "packs" / "support" / "messages" / "metrics.md").read_text()
    for part in ("First, adoption", "Second, whether the work is better", "Third, what we do next", "practice data", "sandbox", "synthetic"):
        assert part in text, part


@pytest.mark.parametrize("kind", KINDS)
def test_each_document_kind_has_a_spec_that_forbids_blame_wording_and_a_claim_of_cause(kind):
    spec = json.loads((ROOT / "packs" / "support" / "docs" / f"{kind}.spec.json").read_text())
    assert spec["kind"] == kind and spec["fields"] and all(f["label"] and (f.get("hint") or f.get("choices")) for f in spec["fields"])
    patterns = [rule["pattern"] for rule in spec["forbid"]]
    assert any(re.search("careless", p) for p in patterns) and any(re.search("resist", p) for p in patterns)
    assert any(re.search("because of the", p) for p in patterns)


def test_the_report_asks_for_the_adoption_the_outcome_what_it_does_not_show_a_staged_comparison_an_owner_and_a_date():
    labels = [f["label"] for f in json.loads((ROOT / "packs" / "support" / "docs" / "adoption-report.spec.json").read_text())["fields"]]
    for want in ("Adoption", "Outcome", "What this does not show", "Recommended staged comparison", "Owner", "Review date"):
        assert want in labels


@pytest.mark.parametrize("kind", KINDS)
def test_the_reference_documents_pass_their_checks_and_blame_or_a_claim_of_cause_fails(kind):
    from fieldkit import docs
    text = (M19 / "solution" / "deliverables" / "support" / f"{kind}.md").read_text()
    spec = docs.load_spec("support", kind)
    assert docs.check_text(spec, text).ok
    assert not docs.check_text(spec, text + "\nThe analyst was careless.\n").ok
    assert not docs.check_text(spec, text + "\nThe analysts refuse to use it.\n").ok
    assert not docs.check_text(spec, text + "\nThe reopen rate fell because of the assist.\n").ok
    assert docs.check_text(spec, text + "\nWe cannot say whether the assist caused it.\n").ok


def test_the_reference_report_quotes_counts_with_denominators_and_never_a_percentage_under_ten_cases():
    text = (M19 / "solution" / "deliverables" / "support" / "adoption-report.md").read_text()
    pairs = re.findall(r"(\d+) of (\d+)", text)
    assert len(pairs) >= 6
    assert not re.search(r"\b\d of [1-9] \(\d", text), "a count out of fewer than 10 cases written with a percentage"


@pytest.mark.parametrize("name", ["checks.json", "optional.checks.json"])
def test_the_checks_files_are_valid_and_every_check_has_a_hint(name):
    data = json.loads((M19 / name).read_text())
    assert data["checks"] and all(c["hint"] and c["run"] and c["assert"] for c in data["checks"])


@pytest.mark.parametrize("target", ["restore-m19:", "restore-m19-solution:", "m19-mocks:", "m19-migrate:", "m19-app:", "m19-test:", "m19-check:"])
def test_the_makefile_has_the_target(target):
    assert any(l.startswith(target) for l in (ROOT / "Makefile").read_text().splitlines())


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_the_lab_headers_are_named_in_identity_py_only(tree):
    app = M19 / tree / "app"
    readers = [p.relative_to(app).as_posix() for p in app.rglob("*.py") if "tests" not in p.parts and "X-Lab" in p.read_text()]
    assert readers == ["identity.py"]


def test_the_cloud_run_script_never_removes_the_database_volume():
    for name in ("tools/cloud_run.sh", "run_check.sh", "services.sh"):
        assert "down -v" not in (M19 / name).read_text(), name


RESTORE_COMMANDS = [["-m", "app.connector", "migrate"], ["-m", "app.evidence", "migrate"], ["-m", "app.ai", "migrate"], ["-m", "app.actions", "migrate"],
                    ["-m", "app.authz", "migrate"], ["-m", "app.release", "migrate"], ["-m", "app.adoption", "migrate"], ["-m", "app.metrics", "migrate"],
                    ["-m", "app.connector", "sync", "--full"], ["-m", "app.observe", "reset"], ["-m", "app.metrics", "load"]]


def test_the_check_puts_the_learners_data_back_in_its_finally_path():
    """The check empties the sessions, the release log and the practice weeks to count from a clean state; the learner's own path wrote them
    (make m19-migrate, the sync, metrics load), so the `finally` of the check runs those commands again, in that order, pass or fail."""
    code = ("sys.path.insert(0, " + repr(str(ROOT / "scripts")) + ")\nimport ast, check_m19 as c\nfrom pathlib import Path\n"
            "main = next(n for n in ast.parse(Path(c.__file__).read_text()).body if isinstance(n, ast.FunctionDef) and n.name == 'main')\n"
            "calls = [ast.unparse(x) for t in ast.walk(main) if isinstance(t, ast.Try) for s in t.finalbody for x in ast.walk(s) if isinstance(x, ast.Call)]\n"
            "print(json.dumps({'commands': c.restore_commands(), 'finally': calls, 'note': c.restore_note(19)}))")
    got = probe(code, M19 / "solution")
    assert got["commands"] == RESTORE_COMMANDS
    assert "e.restore()" in got["finally"]
    assert not any("practice-only" in c or "'app.release'" in c for c in got["finally"])   # no partial reset left behind
    assert "make m19-migrate" in got["note"] and "uv run python -m app.metrics load" in got["note"]
