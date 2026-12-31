"""Module 22: the check script, the restore points, the starting function, the profiles, the reference documents and the kit files. Offline, nothing started."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M22 = ROOT.parent / "m22"
M21 = ROOT.parent / "m21"
CHANGED = {"README.md"}   # module 21 files module 22 edits
ADDED = {"reuse/__init__.py", "reuse/__main__.py", "reuse/profile.py", "reuse/mapping.py", "reuse/reader.py", "reuse/inventory.py", "reuse/evidence.py",
         "reuse/carrier.template.toml", "tests/test_reuse_mapping.py", "tests/test_reuse_profile.py", "tests/test_connector_contract.py"}
DOCS = M22 / "solution" / "deliverables" / "support"
PROMISE = "\nCustomers want this, and it will save INR 10,000 a month.\n"


def probe(code: str, package_root: Path):
    full = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.path.insert(2, {str(ROOT / 'scripts')!r}); "
            "sys.dont_write_bytecode = True\n" + code)
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1,carrier=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m22.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m22-reuse:") and "make m22-mocks" in last and "make db-up" in last and "carrier" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m22-reuse")


def test_the_start_and_solution_apps_differ_only_in_the_one_file_the_learner_writes():
    a, b = files(M22 / "start" / "app"), files(M22 / "solution" / "app")
    assert set(a) == set(b)
    assert sorted(k for k in a if a[k] != b[k]) == ["reuse/mapping.py"]


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_both_apps_keep_every_module_21_file_except_the_ones_this_module_edits(tree):
    base, mine = files(M21 / "solution" / "app"), files(M22 / tree / "app")
    for name, data in base.items():
        assert name in mine, name
        if name not in CHANGED:
            assert mine[name] == data, (tree, name)
    assert set(mine) - set(base) == ADDED


def test_the_starting_function_reads_the_corvane_names_and_the_reference_reads_the_profile():
    code = ("from pathlib import Path\nfrom app.reuse import mapping, profile\n"
            f"p = profile.load(Path({str(DOCS / 'profiles' / 'carrier.toml')!r}))\n"
            "ev = {'event_id': 'EVT-00001', 'shipment_id': 'SHP-1', 'order_id': 'ORD-10001', 'status': 'picked_up', 'hub': 'SIN', 'ts': '2026-11-14T15:00:00+08:00'}\n"
            "print(json.dumps(mapping.map_record(ev, p)))")
    start = probe(code, M22 / "start")
    assert start[0] is None and start[1][0] == "missing_field" and "customer" in start[1][1]
    ref = probe(code, M22 / "solution")
    assert ref[1] is None and ref[0]["modified_at"] == "2026-11-14T07:00:00Z" and ref[0]["id"] == "EVT-00001"


def test_the_starting_mapping_tests_fail_six_and_pass_six_and_the_reference_passes_all_twelve():
    code = ("import importlib, traceback\nm = importlib.import_module('app.tests.test_reuse_mapping')\nbad = ok = 0\n"
            "for n in sorted(dir(m)):\n    if n.startswith('test_'):\n        try:\n            getattr(m, n)(); ok += 1\n"
            "        except Exception:\n            bad += 1\nprint(json.dumps([bad, ok]))")
    assert probe(code, M22 / "start") == [6, 6]
    assert probe(code, M22 / "solution") == [0, 12]


def test_the_reference_profiles_have_no_problem_and_the_corvane_one_says_what_the_connector_code_says():
    code = ("from pathlib import Path\nfrom app.reuse import profile\n"
            f"d = Path({str(DOCS / 'profiles')!r})\n"
            "out = {'problems': [profile.problems(profile.read_dict(d / n)) for n in ('corvane.toml', 'carrier.toml')],"
            " 'same': profile.load(d / 'corvane.toml') == profile.from_code()}\nprint(json.dumps(out))")
    assert probe(code, M22 / "solution") == {"problems": [[], []], "same": True}


def test_the_starter_for_the_second_source_has_16_blanks_and_the_reference_has_none():
    code = ("from pathlib import Path\nfrom app.reuse import profile\n"
            "t = profile.read_dict(Path(profile.__file__).with_name('carrier.template.toml'))\n"
            "print(json.dumps([len(profile.problems(t)), profile.summary(t)]))")
    assert probe(code, M22 / "solution") == [16, "16 blank settings"]


def test_the_two_reference_profiles_read_both_seeded_sources_with_the_numbers_the_page_quotes():
    code = ("from pathlib import Path\nfrom app.reuse import mapping, profile\nfrom mocks.carrier.seed import events\nfrom mocks.ticketing.seed import tickets\n"
            f"d = Path({str(DOCS / 'profiles')!r})\n"
            "def read(p, recs):\n    seen, held, rep, mapped = {}, 0, 0, 0\n    for r in recs:\n        c, why = mapping.map_record(r, p)\n"
            "        if why:\n            held += 1; continue\n        k = (c['id'], c['modified_at']); v = tuple(str(r.get(f, '')) for f in p.compare)\n"
            "        if k not in seen:\n            seen[k] = v; mapped += 1\n        elif seen[k] == v:\n            rep += 1\n        else:\n            held += 1\n"
            "    return [len(recs), mapped, rep, held]\n"
            "tk = [{k: v for k, v in t.items() if k != 'events'} for t in tickets()]\n"
            "print(json.dumps([read(profile.load(d / 'carrier.toml'), events()), read(profile.load(d / 'corvane.toml'), tk)]))")
    assert probe(code, M22 / "solution") == [[107, 98, 9, 0], [60, 60, 0, 0]]


def test_the_reference_proposal_passes_its_check_and_blame_and_a_promise_fail_it():
    from fieldkit import docs
    text = (DOCS / "product-proposal.md").read_text()
    spec = docs.load_spec("support", "product-proposal")
    assert docs.check_text(spec, text).ok
    assert not docs.check_text(spec, text + "\nThe product team was careless.\n").ok
    assert not docs.check_text(spec, text + PROMISE).ok


def test_the_wording_check_needs_no_service_and_shows_the_documented_refusals_on_copies_of_the_reference_proposal(tmp_path):
    (tmp_path / "deliverables").mkdir()
    (tmp_path / "deliverables" / "support").mkdir()
    (tmp_path / "deliverables" / "support" / "product-proposal.md").write_text((DOCS / "product-proposal.md").read_text())
    before = (tmp_path / "deliverables" / "support" / "product-proposal.md").read_bytes()
    p = run_check("wording", "--root", str(tmp_path), ports="ticketing=1,postgres=1,app=1,model=1,carrier=1")
    assert p.returncode == 0 and p.stdout.strip().splitlines()[-1] == "PASS m22-wording", p.stdout
    assert "contains wording that blames a person or a team (not allowed here)" in p.stdout
    assert "promises a saving or claims demand the lab has no data for (not allowed here)" in p.stdout
    assert (tmp_path / "deliverables" / "support" / "product-proposal.md").read_bytes() == before


def test_the_proposal_asks_for_the_seven_things_and_every_field_has_a_hint():
    spec = json.loads((ROOT / "packs" / "support" / "docs" / "product-proposal.spec.json").read_text())
    assert [f["label"] for f in spec["fields"]] == ["Problem", "Who else has it", "Smallest reusable change", "What stays customer-specific",
                                                    "Cost of not doing it", "Owner", "Review date"]
    assert all(f.get("hint") for f in spec["fields"]) and any(re.search("careless", r["pattern"]) for r in spec["forbid"])


def test_the_restore_target_copies_the_dev_and_regression_sets_and_never_the_held_out_set():
    text = (ROOT / "Makefile").read_text()
    block = text.split("restore-m22:")[1].split("restore-m22-solution:")[0]
    assert "../m12/solution/work/dev" in block and "../m12/solution/work/regression" in block and "work/test" not in block
    assert "../m22/start/app" in block and "var/traces.jsonl" in block and "var/reuse.log" in block
    assert "deliverables/support/profiles" in block and "deliverables/support/product-proposal.md" in block


def test_the_mocks_target_starts_the_carrier_and_the_migrate_target_creates_the_tables():
    text = (ROOT / "Makefile").read_text()
    assert "mocks.run ticketing carrier model" in text.split("m22-mocks:")[1].split("m22-migrate:")[0]
    migrate = text.split("m22-migrate:")[1].split("m22-app:")[0]
    for step in ("app.adoption migrate", "app.metrics migrate", "app.observe reset", "app.release migrate", "app.authz migrate"):
        assert f"python -m {step}" in migrate
    assert "RELEASE_CONTROL=$${RELEASE_CONTROL:-on}" in text.split("m22-app:")[1].split("m22-test:")[0]
    assert "down -v" not in migrate


def test_the_message_that_opens_the_lab_asks_for_the_four_things_and_names_nobody_for_blame():
    text = (ROOT / "packs" / "support" / "messages" / "field-feedback.md").read_text()
    for part in ("First, a way to say what differs", "Second, one set of tests", "Third, an honest sort", "Fourth, counts", "sandbox", "synthetic"):
        assert part in text, part
    assert not re.search(r"careless|fault|blame", text, re.I)


def test_no_model_name_appears_in_the_module_22_files():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    bases = [M22, ROOT / "packs" / "support" / "messages" / "field-feedback.md", ROOT / "packs" / "support" / "docs" / "product-proposal.spec.json"]
    for base in bases:
        for p in ([base] if base.is_file() else base.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".json", ".jsonl", ".md", ".html", ".sql", ".example", ".sh", ".yml", ".toml"):
                assert not any(n in p.read_text().lower() for n in names), p


@pytest.mark.parametrize("name", ["checks.json", "optional.checks.json"])
def test_the_checks_files_are_valid_and_every_check_has_a_hint(name):
    data = json.loads((M22 / name).read_text())
    assert data["checks"] and all(c["hint"] and c["run"] and c["assert"] for c in data["checks"])


@pytest.mark.parametrize("target", ["restore-m22:", "restore-m22-solution:", "m22-mocks:", "m22-migrate:", "m22-app:", "m22-test:", "m22-check:"])
def test_the_makefile_has_the_target(target):
    assert any(l.startswith(target) for l in (ROOT / "Makefile").read_text().splitlines())


def test_the_cloud_run_script_never_removes_the_database_volume():
    for name in ("tools/cloud_run.sh", "run_check.sh", "services.sh"):
        assert "down -v" not in (M22 / name).read_text(), name


def test_the_reader_replaces_only_the_question_put_to_the_source_so_the_retry_is_the_connectors_own():
    text = (M22 / "solution" / "app" / "reuse" / "reader.py").read_text()
    assert "class ProfiledSource(TicketSource)" in text and "def list_tickets" in text
    assert "def _get" not in text and "def _wait_seconds" not in text and "def read_all" not in text


def test_the_check_puts_the_learners_data_back_in_its_finally_path():
    code = ("import ast, check_m22 as c\nfrom pathlib import Path\n"
            "main = next(n for n in ast.parse(Path(c.__file__).read_text()).body if isinstance(n, ast.FunctionDef) and n.name == 'main')\n"
            "calls = [ast.unparse(x) for t in ast.walk(main) if isinstance(t, ast.Try) for s in t.finalbody for x in ast.walk(s) if isinstance(x, ast.Call)]\n"
            "print(json.dumps({'finally': calls, 'note': c.base.restore_note(22), 'needs': list(c.NEEDS)}))")
    got = probe(code, M22 / "solution")
    assert "e.restore()" in got["finally"] and "make m22-migrate" in got["note"] and "uv run python -m app.metrics load" in got["note"]
    assert got["needs"] == ["postgres", "ticketing", "carrier", "model"]


def test_the_check_expects_the_counts_the_inventory_prints():
    code = ("from pathlib import Path\nfrom app.reuse import inventory, profile\n"
            f"d = Path({str(DOCS / 'profiles')!r})\n"
            "a, b = profile.load(d / 'corvane.toml'), profile.load(d / 'carrier.toml')\n"
            "print(json.dumps([inventory.differing(a, b), len(profile.NAMES)]))")
    assert probe(code, M22 / "solution") == [17, 26]
