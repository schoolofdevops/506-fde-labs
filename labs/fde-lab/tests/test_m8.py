"""Module 8: the check script, the reference files and the fixtures for the optional ID mapping. Offline."""
import csv
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M8 = ROOT.parent / "m8"
FIXTURES = ROOT / "packs" / "support" / "fixtures"
sys.path.insert(0, str(ROOT / "scripts"))

import check_m8  # noqa: E402


def load(path: Path):
    spec = importlib.util.spec_from_file_location(f"map_ids_{path.parent.parent.name}", path)
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    mod.FIXTURES = FIXTURES  # in the lab the script sits in m8/ next to packs/; here it sits in a restore folder
    return mod


def run_check(*args, ports="ticketing=1,postgres=1"):
    env = {"HOME": str(Path.home()), "PATH": "/usr/bin:/bin", "FDE_PORT_OVERRIDES": ports}
    import os
    env["PATH"] = os.environ["PATH"]
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m8.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


@pytest.mark.parametrize("which,final", [("core", "m8-connector"), ("schema", "m8-schema"), ("map", "m8-map")])
def test_check_with_nothing_running_is_exit_2_and_says_what_to_start(which, final):
    p = run_check(which)
    assert p.returncode == 2
    last = p.stdout.strip().splitlines()[-1]
    assert last.startswith(f"SKIP {final}:") and "make m8-ticketing" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m8-connector")


def test_the_reference_mapping_functions_give_the_expected_rows():
    ref = load(M8 / "solution" / "work" / "map_ids.py")
    versions = ref.read_csv("document-versions.csv")
    plans = {ref.normalize_customer(r["account_ref"]): r["plan"] for r in ref.read_csv("entitlements.csv")}
    assert plans == {"CUS-1042": "enterprise", "CUS-2210": "standard", "CUS-0877": "standard"}
    assert ref.version_in_force(versions, "DOC-101", "2026-10-05") == 2  # version 3 only starts on 2026-10-20
    assert ref.version_in_force(versions, "DOC-204", "2026-10-06") == 2
    assert ref.version_in_force(versions, "DOC-310", "2026-10-07") == 1
    assert [r[3:] for r in check_m8.EXPECTED_MAP] == [["DOC-101", "2"], ["DOC-204", "2"], ["DOC-310", "1"]]


def test_the_starting_mapping_functions_are_wrong_in_the_two_ways_the_lab_shows():
    start = load(M8 / "start" / "work" / "map_ids.py")
    assert start.normalize_customer("CUS2210") != "CUS-2210"
    assert start.normalize_customer("877") != "CUS-0877"
    versions = start.read_csv("document-versions.csv")
    assert start.version_in_force(versions, "DOC-101", "2026-10-05") == 3


def test_the_fixtures_are_synthetic_and_have_the_columns_the_script_reads():
    for name, cols in (("entitlements.csv", {"account_ref", "plan"}), ("document-versions.csv", {"doc_id", "version", "effective_date"})):
        with (FIXTURES / name).open(newline="") as f:
            assert cols <= set(csv.DictReader(f).fieldnames)


def test_the_start_and_solution_apps_differ_only_where_the_lab_says():
    differing = []
    for p in sorted((M8 / "start" / "app").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            q = M8 / "solution" / "app" / p.relative_to(M8 / "start" / "app")
            if not q.is_file() or p.read_bytes() != q.read_bytes():
                differing.append(str(p.relative_to(M8 / "start" / "app")))
    assert differing == ["connector/rules.py", "connector/source.py", "connector/store.py"]


def test_the_app_never_names_the_database_url_variable_so_the_module_7_finding_stays_true():
    for tree in ("start", "solution"):
        for p in (M8 / tree / "app").rglob("*.py"):
            if "tests" not in p.parts:
                assert "DATABASE_URL" not in p.read_text(), p
