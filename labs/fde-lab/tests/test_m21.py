"""Module 21: the check script, the restore points, the starting gap, the runbook files and the kit files. Offline, nothing started."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M21 = ROOT.parent / "m21"
M20 = ROOT.parent / "m20"
CHANGED = {"README.md"}   # module 20 files module 21 edits
ADDED = {"handover/__init__.py", "handover/__main__.py", "handover/access.py", "handover/drill.py", "handover/ownership.py", "handover/ownership.default.toml",
         "handover/pack.py", "handover/perms.py", "handover/rules.py", "handover/runbook.py", "tests/test_handover_rules.py",
         "tests/test_handover_runbook.py", "tests/test_handover_ownership.py"}
KINDS = ("runbook", "drill-plan", "handover-note")
DOCS = M21 / "solution" / "deliverables" / "support"
TEMPLATE = ROOT / "packs" / "support" / "docs" / "runbook.template.md"


def probe(code: str, package_root: Path):
    full = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.path.insert(2, {str(ROOT / 'scripts')!r}); "
            "sys.dont_write_bytecode = True\n" + code)
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m21.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m21-handover:") and "make m21-mocks" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m21-handover")


def test_the_start_and_solution_apps_differ_only_in_the_one_file_the_learner_writes():
    a, b = files(M21 / "start" / "app"), files(M21 / "solution" / "app")
    assert set(a) == set(b)
    assert sorted(k for k in a if a[k] != b[k]) == ["handover/rules.py"]


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_both_apps_keep_every_module_20_file_except_the_ones_this_module_edits(tree):
    base, mine = files(M20 / "solution" / "app"), files(M21 / tree / "app")
    for name, data in base.items():
        assert name in mine, name
        if name not in CHANGED:
            assert mine[name] == data, (tree, name)
    assert set(mine) - set(base) == ADDED


def test_the_starting_function_lets_every_step_through_and_the_reference_says_why_not():
    code = ("from app.handover import rules\nfrom app.handover.runbook import Step\n"
            "steps = [Step(3, 'a', 'report', 'uv run python -m app.observe summary'), Step(4, 'b', 'x', '')]\n"
            "print(json.dumps([rules.refusal(s, 'admin') for s in steps]))")
    assert probe(code, M21 / "start") == [None, None]
    out = probe(code, M21 / "solution")
    assert out[0].startswith("step 3: no such command: app.observe summary") and out[1] == "step 4: has no command to run"


def test_the_starter_runbook_fails_exactly_where_the_page_says_and_the_reference_runbook_fails_nowhere():
    code = ("from pathlib import Path\nfrom app.handover import rules, runbook\n"
            f"starter = runbook.parse(Path({str(TEMPLATE)!r}).read_text())\nref = runbook.parse(Path({str(DOCS / 'runbook.md')!r}).read_text())\n"
            "out = {'starter': [s.n for s in starter.steps if rules.refusal(s, 'admin')], 'starter_missing': runbook.missing_topics(starter),"
            " 'starter_owner': starter.owner, 'ref': [s.n for s in ref.steps if rules.refusal(s, 'admin')],"
            " 'ref_missing': runbook.missing_topics(ref), 'ref_owner': ref.owner, 'ref_steps': len(ref.steps),"
            " 'vendor': [s.n for s in starter.steps if rules.refusal(s, 'vendor_engineer')]}\nprint(json.dumps(out))")
    assert probe(code, M21 / "solution") == {"starter": [3, 6], "starter_missing": ["rollback"], "starter_owner": "dmitri", "ref": [], "ref_missing": [],
                                             "ref_owner": "kenji", "ref_steps": 11, "vendor": [3]}


def test_the_reference_runbook_is_the_starter_with_four_changes():
    new, ref = TEMPLATE.read_text().splitlines(), (DOCS / "runbook.md").read_text().splitlines()
    removed = [l for l in new if l not in ref]
    added = [l for l in ref if l not in new]
    assert sorted(removed) == sorted(["dmitri", "- run: uv run python -m app.observe summary", "- run: uv run python -m app.release traffic --as tomas",
                                      "- expect: pages opened as tomas",
                                      "- if it fails: check that generation is on (step 8) and that the stage is not replay."])
    assert "kenji" in added and "- run: uv run python -m app.observe report" in added and "### Step 11. Roll back the release" in added


def test_the_check_scripts_starter_problems_are_the_ones_the_code_prints():
    # the drill is imported first: check_m21 imports the working copy's app, which holds app.handover only from module 21 on
    code = ("from app.handover import drill\nimport check_m21 as c\n"
            "print(json.dumps([drill.owner_problem('dmitri').startswith(c.STARTER_PROBLEMS[0])]))")
    assert probe(code, M21 / "solution") == [True]


@pytest.mark.parametrize("kind,name", [("runbook", "runbook.md"), ("drill-plan", "drill-plan.md"), ("handover-note", "handover-note.md")])
def test_the_reference_documents_pass_their_checks_and_blame_fails(kind, name):
    from fieldkit import docs
    text = (DOCS / name).read_text()
    spec = docs.load_spec("support", kind)
    assert docs.check_text(spec, text).ok
    assert not docs.check_text(spec, text + "\nThe administrator was careless.\n").ok


def test_the_starter_runbook_passes_its_document_check_so_only_the_drill_finds_the_gaps():
    from fieldkit import docs
    assert docs.check_text(docs.load_spec("support", "runbook"), TEMPLATE.read_text()).ok


def test_the_handover_note_forbids_a_promise_of_a_saving():
    from fieldkit import docs
    spec = docs.load_spec("support", "handover-note")
    text = (DOCS / "handover-note.md").read_text()
    assert not docs.check_text(spec, text + "\nThis will save INR 10,000 a month.\n").ok


def test_the_reference_ownership_file_has_no_problem_and_the_starting_rows_have_two():
    code = ("from pathlib import Path\nfrom app.handover import ownership\n"
            f"ref = ownership.parse(Path({str(DOCS / 'ownership.toml')!r}).read_text())\n"
            "start = ownership.parse(Path(ownership.__file__).with_name('ownership.default.toml').read_text())\n"
            "print(json.dumps([ownership.problems(ref), len(ownership.problems(start)), len(ref)]))")
    assert probe(code, M21 / "solution") == [[], 2, 10]


def test_the_reference_grant_is_one_exact_command_approved_by_someone_else_at_corvane():
    code = ("from pathlib import Path\nfrom app.handover import perms\n"
            f"g, problems = perms.load_grants(Path({str(M21 / 'solution' / 'optional' / 'grants.toml')!r}).read_text())\n"
            "print(json.dumps([[[x.user, x.command, x.approved_by] for x in g], problems]))")
    assert probe(code, M21 / "solution") == [[["kenji", "app.release traffic --as tomas", "farah"]], []]


def test_the_restore_target_copies_the_dev_and_regression_sets_and_never_the_held_out_set():
    text = (ROOT / "Makefile").read_text()
    block = text.split("restore-m21:")[1].split("restore-m21-solution:")[0]
    assert "../m12/solution/work/dev" in block and "../m12/solution/work/regression" in block and "work/test" not in block
    assert "../m21/start/app" in block and "var/traces.jsonl" in block
    for name in ("runbook.md", "ownership.toml", "grants.toml", "drill-result.json", "drill-plan.md", "handover-note.md", "handover-pack"):
        assert f"deliverables/support/{name}" in block


def test_the_migrate_target_creates_the_tables_and_empties_the_trace_file_and_the_page_target_turns_release_control_on():
    text = (ROOT / "Makefile").read_text()
    migrate = text.split("m21-migrate:")[1].split("m21-app:")[0]
    for step in ("app.adoption migrate", "app.metrics migrate", "app.observe reset", "app.release migrate", "app.authz migrate"):
        assert f"python -m {step}" in migrate
    assert "RELEASE_CONTROL=$${RELEASE_CONTROL:-on}" in text.split("m21-app:")[1].split("m21-test:")[0]
    assert "down -v" not in migrate


def test_no_model_name_appears_in_the_module_21_files():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    bases = [M21, ROOT / "packs" / "support" / "messages" / "handover.md", TEMPLATE]
    bases += [ROOT / "packs" / "support" / "docs" / f"{k}.spec.json" for k in KINDS]
    for base in bases:
        for p in ([base] if base.is_file() else base.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".json", ".jsonl", ".md", ".html", ".sql", ".example", ".sh", ".yml", ".toml"):
                assert not any(n in p.read_text().lower() for n in names), p


def test_the_message_that_opens_the_lab_asks_for_the_three_things_and_names_nobody_for_blame():
    text = (ROOT / "packs" / "support" / "messages" / "handover.md").read_text()
    for part in ("First, a runbook Kenji can follow", "Second, who owns what", "Third, one pack", "missing", "sandbox", "synthetic"):
        assert part in text, part


@pytest.mark.parametrize("kind", KINDS)
def test_each_document_kind_has_a_spec_with_a_hint_for_every_field_and_a_blame_rule(kind):
    spec = json.loads((ROOT / "packs" / "support" / "docs" / f"{kind}.spec.json").read_text())
    assert spec["kind"] == kind and spec["fields"] and all(f["label"] and (f.get("hint") or f.get("choices")) for f in spec["fields"])
    assert any(re.search("careless", rule["pattern"]) for rule in spec["forbid"])


def test_the_runbook_asks_for_an_owner_steps_escalation_risks_and_a_date():
    spec = json.loads((ROOT / "packs" / "support" / "docs" / "runbook.spec.json").read_text())
    assert [f["label"] for f in spec["fields"]] == ["Owner", "Steps", "Escalation routes", "Unresolved risks", "Review date"]


@pytest.mark.parametrize("name", ["checks.json", "optional.checks.json"])
def test_the_checks_files_are_valid_and_every_check_has_a_hint(name):
    data = json.loads((M21 / name).read_text())
    assert data["checks"] and all(c["hint"] and c["run"] and c["assert"] for c in data["checks"])


@pytest.mark.parametrize("target", ["restore-m21:", "restore-m21-solution:", "m21-mocks:", "m21-migrate:", "m21-app:", "m21-test:", "m21-check:"])
def test_the_makefile_has_the_target(target):
    assert any(l.startswith(target) for l in (ROOT / "Makefile").read_text().splitlines())


def test_every_command_a_reference_runbook_step_names_is_in_the_permission_table_or_the_makefile():
    code = ("from pathlib import Path\nfrom app.handover import perms, runbook\n"
            f"ref = runbook.parse(Path({str(DOCS / 'runbook.md')!r}).read_text())\n"
            "print(json.dumps([perms.lookup(s.run) is not None for s in ref.steps]))")
    assert probe(code, M21 / "solution") == [True] * 11


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_the_lab_headers_are_named_in_identity_py_only(tree):
    app = M21 / tree / "app"
    readers = [p.relative_to(app).as_posix() for p in app.rglob("*.py") if "tests" not in p.parts and "X-Lab" in p.read_text()]
    assert readers == ["identity.py"]


def test_the_cloud_run_script_never_removes_the_database_volume():
    for name in ("tools/cloud_run.sh", "run_check.sh", "services.sh"):
        assert "down -v" not in (M21 / name).read_text(), name


def test_the_drill_runs_steps_as_a_list_of_words_and_never_through_a_shell():
    text = (M21 / "solution" / "app" / "handover" / "drill.py").read_text()
    assert "shell=True" not in text and "os.system" not in text


def test_the_check_puts_the_learners_data_back_in_its_finally_path():
    """The check runs the drill (rollback, revoke, switch) and empties the sessions, the release log and the practice weeks; its `finally` runs
    the learner's own commands again (migrate, the sync, metrics load), in that order, pass or fail."""
    # the drill is imported first: check_m21 imports the working copy's app, which holds app.handover only from module 21 on
    code = ("from app.handover import drill\nimport ast, check_m21 as c\nfrom pathlib import Path\n"
            "main = next(n for n in ast.parse(Path(c.__file__).read_text()).body if isinstance(n, ast.FunctionDef) and n.name == 'main')\n"
            "calls = [ast.unparse(x) for t in ast.walk(main) if isinstance(t, ast.Try) for s in t.finalbody for x in ast.walk(s) if isinstance(x, ast.Call)]\n"
            "print(json.dumps({'commands': c.base.restore_commands(), 'finally': calls, 'note': c.base.restore_note(21)}))")
    got = probe(code, M21 / "solution")
    assert [c[1] for c in got["commands"]] == ["app.connector", "app.evidence", "app.ai", "app.actions", "app.authz", "app.release", "app.adoption",
                                               "app.metrics", "app.connector", "app.observe", "app.metrics"]
    assert got["commands"][-3:] == [["-m", "app.connector", "sync", "--full"], ["-m", "app.observe", "reset"], ["-m", "app.metrics", "load"]]
    assert "e.restore()" in got["finally"]
    assert not any("practice-only" in c or "'app.release'" in c or "'app.authz'" in c for c in got["finally"])
    assert "make m21-migrate" in got["note"] and "uv run python -m app.metrics load" in got["note"]
