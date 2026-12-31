"""Module 20: the check script, the restore points, the starting gap, the model files and the kit files. Offline, nothing started."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M20 = ROOT.parent / "m20"
M19 = ROOT.parent / "m19"
CHANGED = {"README.md"}   # module 19 files module 20 edits
ADDED = {"economics/__init__.py", "economics/__main__.py", "economics/assumptions.default.toml", "economics/measured.py", "economics/model.py",
         "economics/money.py", "economics/rules.py", "economics/store.py", "tests/test_economics_rules.py", "tests/test_economics_model.py",
         "tests/test_economics_measured.py"}
KINDS = ("recommendation", "guarantee-reply")
DOCS = M20 / "solution" / "deliverables" / "support"


def probe(code: str, package_root: Path):
    full = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.path.insert(2, {str(ROOT / 'scripts')!r}); "
            "sys.dont_write_bytecode = True\n" + code)
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m20.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m20-economics:") and "make m20-mocks" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m20-economics")


def test_the_start_and_solution_apps_differ_only_in_the_one_file_the_learner_writes():
    a, b = files(M20 / "start" / "app"), files(M20 / "solution" / "app")
    assert set(a) == set(b)
    assert sorted(k for k in a if a[k] != b[k]) == ["economics/rules.py"]


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_both_apps_keep_every_module_19_file_except_the_ones_this_module_edits(tree):
    base, mine = files(M19 / "solution" / "app"), files(M20 / tree / "app")
    for name, data in base.items():
        assert name in mine, name
        if name not in CHANGED:
            assert mine[name] == data, (tree, name)
    assert set(mine) - set(base) == ADDED


def test_the_starting_function_returns_every_digit_and_the_reference_rounds_and_refuses_small_counts():
    code = ("from decimal import Decimal\nfrom app.economics import rules\n"
            "out = [str(rules.cost_per_accepted(Decimal('26.75'), 10))]\n"
            "try:\n    rules.cost_per_accepted(Decimal('100'), 0)\n    out.append('no error')\nexcept ArithmeticError:\n    out.append('ArithmeticError')\n"
            "print(json.dumps(out))")
    assert probe(code, M20 / "start") == ["2.675", "ArithmeticError"]
    code = ("from decimal import Decimal\nfrom app.economics import rules\n"
            "out = [str(rules.cost_per_accepted(Decimal('26.75'), 10)), str(rules.cost_per_accepted(Decimal('39400'), 1350)), rules.MIN_ACCEPTED]\n"
            "for args in ((Decimal('100'), 9), (Decimal('100'), 0), (Decimal('100'), -1), (Decimal('-1'), 50)):\n"
            "    try:\n        rules.cost_per_accepted(*args)\n        out.append('no error')\n    except ValueError as e:\n        out.append(str(e))\n"
            "print(json.dumps(out))")
    out = probe(code, M20 / "solution")
    assert out[:3] == ["2.68", "29.19", 10] and out[3] == "9 successful tasks is under 10: too few to divide a cost by" and all(m != "no error" for m in out[3:])


@pytest.mark.parametrize("value,want", [("2.675", "2.68"), ("1.005", "1.01"), ("0.125", "0.13"), ("-0.125", "-0.13"), ("29.185185", "29.19"), ("0", "0.00"), ("100", "100.00")])
def test_the_money_helper_rounds_half_up_from_the_exact_value(value, want):
    code = f"from decimal import Decimal\nfrom app.economics.money import money\nprint(json.dumps(str(money(Decimal({value!r})))))"
    assert probe(code, M20 / "solution") == want


def test_the_money_helper_refuses_a_float():
    code = ("from app.economics.money import money\n"
            "try:\n    money(2.675)\n    print(json.dumps('no error'))\nexcept TypeError:\n    print(json.dumps('TypeError'))")
    assert probe(code, M20 / "solution") == "TypeError"


def test_the_check_scripts_own_working_agrees_with_the_model_on_every_variant_of_the_assumptions():
    code = ("from decimal import Decimal\nfrom pathlib import Path\nfrom app.economics import model\nimport check_m20 as c\n"
            "text = Path(model.__file__).with_name('assumptions.default.toml').read_text()\n"
            "out = []\n"
            "for edit in ({}, {'adoption': 30}, {'adoption': 30, 'acceptance': 60}, {'reopen_rate': 10}, {'adoption': 0}, {'acceptance': 100, 'cash_share': 100}):\n"
            "    t = c.with_expected(text, **edit) if edit else text\n"
            "    p = model.parse(t)\n    results, be, rec = model.evaluate(p)\n"
            "    got = json.loads(json.dumps(model.as_json('f', p, results, be, rec, None)))\n"
            "    out.append(c.compare_months(got, c.worked(t), str(edit)))\n"
            "print(json.dumps(out))")
    assert probe(code, M20 / "solution") == [None] * 6


def test_the_reference_assumptions_are_the_end_of_part_c():
    code = ("from pathlib import Path\nfrom app.economics import model\nimport check_m20 as c\n"
            f"text = Path({str(DOCS / 'assumptions.toml')!r}).read_text()\n"
            "default = Path(model.__file__).with_name('assumptions.default.toml').read_text()\n"
            "p = model.parse(text)\nresults, be, rec = model.evaluate(p)\n"
            "print(json.dumps([text == c.with_expected(default, adoption=30, acceptance=60), rec[0], str(results['expected']['net']), str(be['acceptance'])]))")
    assert probe(code, M20 / "solution") == [True, "redesign", "-5200.00", "67.8"]


def test_the_restore_target_copies_the_dev_and_regression_sets_and_never_the_held_out_set():
    text = (ROOT / "Makefile").read_text()
    block = text.split("restore-m20:")[1].split("restore-m20-solution:")[0]
    assert "../m12/solution/work/dev" in block and "../m12/solution/work/regression" in block and "work/test" not in block
    assert "../m20/start/app" in block and "var/traces.jsonl" in block
    for name in ("assumptions.toml", "recommendation.md", "guarantee-reply.md"):
        assert f"deliverables/support/{name}" in block


def test_the_migrate_target_creates_the_tables_and_empties_the_trace_file_and_the_page_target_turns_release_control_on():
    text = (ROOT / "Makefile").read_text()
    migrate = text.split("m20-migrate:")[1].split("m20-app:")[0]
    for step in ("app.adoption migrate", "app.metrics migrate", "app.observe reset", "app.release migrate"):
        assert f"python -m {step}" in migrate
    assert "RELEASE_CONTROL=$${RELEASE_CONTROL:-on}" in text.split("m20-app:")[1].split("m20-test:")[0]
    assert "down -v" not in migrate


def test_no_model_name_appears_in_the_module_20_files():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    bases = [M20, ROOT / "packs" / "support" / "messages" / "business-case.md", ROOT / "packs" / "support" / "messages" / "guarantee-request.md"]
    bases += [ROOT / "packs" / "support" / "docs" / f"{k}.spec.json" for k in KINDS]
    for base in bases:
        for p in ([base] if base.is_file() else base.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".json", ".jsonl", ".md", ".html", ".sql", ".example", ".sh", ".yml", ".toml"):
                assert not any(n in p.read_text().lower() for n in names), p


def test_the_message_that_opens_the_lab_asks_for_the_three_things():
    text = (ROOT / "packs" / "support" / "messages" / "business-case.md").read_text()
    for part in ("First, the cost of one useful draft", "Second, what the hours are worth", "Third, a range and a recommendation", "practice data", "sandbox", "synthetic"):
        assert part in text, part


def test_the_message_of_the_optional_section_asks_for_a_reply_that_is_not_a_promise():
    text = (ROOT / "packs" / "support" / "messages" / "guarantee-request.md").read_text()
    for part in ("guaranteed saving", "what we can commit to", "what we cannot", "synthetic"):
        assert part in text, part


@pytest.mark.parametrize("kind", KINDS)
def test_each_document_kind_has_a_spec_that_forbids_a_promise_of_a_saving(kind):
    spec = json.loads((ROOT / "packs" / "support" / "docs" / f"{kind}.spec.json").read_text())
    assert spec["kind"] == kind and spec["fields"] and all(f["label"] and (f.get("hint") or f.get("choices")) for f in spec["fields"])
    patterns = [rule["pattern"] for rule in spec["forbid"]]
    assert any(re.search("will save", p) for p in patterns) and any(re.search("guarantee", p) for p in patterns)


def test_the_recommendation_asks_for_one_of_four_answers_the_cost_capacity_and_cash_what_is_not_counted_a_decision_an_owner_and_a_date():
    spec = json.loads((ROOT / "packs" / "support" / "docs" / "recommendation.spec.json").read_text())
    labels = [f["label"] for f in spec["fields"]]
    for want in ("Recommendation", "Cost per successful task", "Capacity and cash", "Break-even", "Assumptions", "What is not counted", "Decision asked for", "Owner", "Review date"):
        assert want in labels
    assert next(f for f in spec["fields"] if f["label"] == "Recommendation")["choices"] == ["renew", "redesign", "expand", "stop"]


@pytest.mark.parametrize("kind", KINDS)
def test_the_reference_documents_pass_their_checks_and_a_promise_or_blame_fails(kind):
    from fieldkit import docs
    text = (DOCS / f"{kind}.md").read_text()
    spec = docs.load_spec("support", kind)
    assert docs.check_text(spec, text).ok
    assert not docs.check_text(spec, text + "\nThis will save INR 10,000 a month.\n").ok
    assert not docs.check_text(spec, text + "\nWe guarantee a saving of 5,000.\n").ok
    assert not docs.check_text(spec, text + "\nThe analyst was careless.\n").ok
    assert docs.check_text(spec, text + "\nWe cannot guarantee a saving.\n").ok


def test_every_figure_in_the_reference_recommendation_is_one_the_command_prints():
    code = ("import re\nfrom pathlib import Path\nfrom app.economics import model\nimport check_m20 as c\n"
            f"p = model.parse(Path({str(DOCS / 'assumptions.toml')!r}).read_text())\nresults, be, rec = model.evaluate(p)\n"
            "shown = c.output_numbers(model.render('f', p, results, be, rec, 'practice 39.9% 74.6% 8.5%'))\n"
            "out = {}\n"
            f"for kind in ('recommendation', 'guarantee-reply'):\n    text = Path({str(DOCS)!r}, kind + '.md').read_text()\n    out[kind] = c.figure_problem(text, shown)\n"
            "print(json.dumps(out))")
    assert probe(code, M20 / "solution") == {"recommendation": None, "guarantee-reply": None}


@pytest.mark.parametrize("name", ["checks.json", "optional.checks.json"])
def test_the_checks_files_are_valid_and_every_check_has_a_hint(name):
    data = json.loads((M20 / name).read_text())
    assert data["checks"] and all(c["hint"] and c["run"] and c["assert"] for c in data["checks"])


@pytest.mark.parametrize("target", ["restore-m20:", "restore-m20-solution:", "m20-mocks:", "m20-migrate:", "m20-app:", "m20-test:", "m20-check:"])
def test_the_makefile_has_the_target(target):
    assert any(l.startswith(target) for l in (ROOT / "Makefile").read_text().splitlines())


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_the_lab_headers_are_named_in_identity_py_only(tree):
    app = M20 / tree / "app"
    readers = [p.relative_to(app).as_posix() for p in app.rglob("*.py") if "tests" not in p.parts and "X-Lab" in p.read_text()]
    assert readers == ["identity.py"]


def test_the_cloud_run_script_never_removes_the_database_volume():
    for name in ("tools/cloud_run.sh", "run_check.sh", "services.sh"):
        assert "down -v" not in (M20 / name).read_text(), name


def test_the_check_puts_the_learners_data_back_in_its_finally_path():
    """The check empties the sessions, the release log and the practice weeks; its `finally` runs the learner's own commands again (migrate,
    the sync, metrics load), in that order, pass or fail."""
    code = ("sys.path.insert(0, " + repr(str(ROOT / "scripts")) + ")\nimport ast, check_m20 as c\nfrom pathlib import Path\n"
            "main = next(n for n in ast.parse(Path(c.__file__).read_text()).body if isinstance(n, ast.FunctionDef) and n.name == 'main')\n"
            "calls = [ast.unparse(x) for t in ast.walk(main) if isinstance(t, ast.Try) for s in t.finalbody for x in ast.walk(s) if isinstance(x, ast.Call)]\n"
            "print(json.dumps({'commands': c.base.restore_commands(), 'finally': calls, 'note': c.base.restore_note(20)}))")
    got = probe(code, M20 / "solution")
    assert [c[1] for c in got["commands"]] == ["app.connector", "app.evidence", "app.ai", "app.actions", "app.authz", "app.release", "app.adoption",
                                               "app.metrics", "app.connector", "app.observe", "app.metrics"]
    assert got["commands"][-3:] == [["-m", "app.connector", "sync", "--full"], ["-m", "app.observe", "reset"], ["-m", "app.metrics", "load"]]
    assert "e.restore()" in got["finally"]
    assert not any("practice-only" in c or "'app.release'" in c for c in got["finally"])
    assert "make m20-migrate" in got["note"] and "uv run python -m app.metrics load" in got["note"]


def test_the_economics_code_uses_no_binary_float_for_money():
    for tree in ("start", "solution"):
        for name in ("money.py", "model.py", "rules.py"):
            text = (M20 / tree / "app" / "economics" / name).read_text()
            assert not re.search(r"\bfloat\(|\bround\(", text.replace('"""', "\n"), re.M) or name == "money.py", (tree, name)
