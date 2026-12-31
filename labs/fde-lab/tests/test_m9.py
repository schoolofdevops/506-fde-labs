"""Module 9: the check script, the restore points, the seed data and the assistant's patch. Offline."""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M9 = ROOT.parent / "m9"


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    sys.modules[name] = mod  # a dataclass looks its module up here
    spec.loader.exec_module(mod)
    return mod


def run_check(*args, ports="ticketing=1,postgres=1,app=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m9.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


@pytest.mark.parametrize("which,final", [("core", "m9-slice"), ("assistant", "m9-assistant"), ("demo", "m9-demo")])
def test_check_with_nothing_running_is_exit_2_and_says_what_to_start(which, final):
    p = run_check(which)
    assert p.returncode == 2
    last = p.stdout.strip().splitlines()[-1]
    assert last.startswith(f"SKIP {final}:") and "make m9-ticketing" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m9-slice")


def test_the_starting_export_rule_has_the_bug_the_lab_shows_and_the_reference_does_not():
    start = load(M9 / "start" / "app" / "evidence" / "rules.py", "rules_start")
    ref = load(M9 / "solution" / "app" / "evidence" / "rules.py", "rules_ref")
    plan = {"export_limit_per_day": 0, "valid_from": date(2026, 1, 1), "valid_to": date(2026, 12, 31)}
    assert start.export_allowance(plan, date(2026, 10, 5)).allowed is True    # a plan with zero exports reads as unlimited
    assert ref.export_allowance(plan, date(2026, 10, 5)).allowed is False
    last_day = {**plan, "export_limit_per_day": 10, "valid_to": date(2026, 10, 5)}
    assert start.export_allowance(last_day, date(2026, 10, 5)).allowed and ref.export_allowance(last_day, date(2026, 10, 5)).allowed


def test_the_start_and_solution_apps_differ_only_where_the_lab_says():
    differing = []
    for base in (M9 / "start" / "app", M9 / "solution" / "app"):
        for p in sorted(base.rglob("*")):
            other = (M9 / "solution" / "app" if base.name == "app" and "start" in base.parts else M9 / "start" / "app") / p.relative_to(base)
            if p.is_file() and "__pycache__" not in p.parts and (not other.is_file() or p.read_bytes() != other.read_bytes()):
                differing.append(str(p.relative_to(base)))
    assert sorted(set(differing)) == sorted([
        "evidence/items.py", "evidence/lookup.py", "evidence/rules.py", "main.py", "templates/evidence_item.html",
        "tests/test_entitlement_rule.py", "tests/test_expiry.py", "tests/test_expiry_missed.py"])


def test_the_start_app_is_the_module_8_reference_plus_the_supplied_evidence_files():
    m8 = ROOT.parent / "m8" / "solution" / "app"
    for p in m8.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts and p.relative_to(m8).as_posix() not in ("main.py",):
            q = M9 / "start" / "app" / p.relative_to(m8)
            assert q.is_file() and q.read_bytes() == p.read_bytes(), p.relative_to(m8)


def test_the_seed_data_is_synthetic_and_has_the_shape_the_schema_needs():
    seed = load(M9 / "solution" / "app" / "evidence" / "seed.py", "seed_ref")
    assert all(re.fullmatch(r"CUS-\d{4}", e["customer_id"]) and e["plan"] in ("free", "standard", "enterprise") for e in seed.ENTITLEMENTS)
    assert len({e["customer_id"] for e in seed.ENTITLEMENTS}) == len(seed.ENTITLEMENTS)
    assert all(re.fullmatch(r"DOC-\d{3}", d["doc_id"]) and d["authority"] in ("policy", "runbook", "past_resolution") for d in seed.DOCUMENTS)
    assert len({(d["doc_id"], d["version"]) for d in seed.DOCUMENTS}) == len(seed.DOCUMENTS)
    assert {"CUS-1042", "CUS-2210", "CUS-0877"} <= {e["customer_id"] for e in seed.ENTITLEMENTS}  # the three traced tickets
    assert all(d["source_url"].startswith("https://help.example.test/") for d in seed.DOCUMENTS)


def test_the_assistants_patch_applies_to_the_finished_core_and_misses_the_day_a_plan_ends(tmp_path):
    shutil.copytree(M9 / "start" / "app", tmp_path / "app")
    rules = tmp_path / "app" / "evidence" / "rules.py"
    text = rules.read_text()
    fixed = text.replace("    if not limit:  # no limit set\n        return Allowance(True, None, \"unlimited\")\n",
                         "    if limit is None:\n        return Allowance(True, None, \"unlimited\")\n    if limit == 0:\n        return Allowance(False, 0, \"plan_has_no_export\")\n")
    assert fixed != text
    rules.write_text(fixed)
    patch = M9 / "start" / "work" / "assistant.patch"
    done = subprocess.run(["patch", "-p1", "-i", str(patch)], cwd=tmp_path, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    mod = load(rules, "rules_patched")
    today = date(2026, 11, 1)
    assert mod.expiring_soon({"valid_to": date(2026, 11, 11)}, today) is True       # what the assistant tested
    assert mod.expiring_soon({"valid_to": today}, today) is False                    # what it missed: the plan ends today
    assert (tmp_path / "app" / "tests" / "test_expiry.py").is_file()


def test_the_app_never_names_the_database_url_variable_so_the_module_7_finding_stays_true():
    for tree in ("start", "solution"):
        for p in (M9 / tree / "app").rglob("*.py"):
            if "tests" not in p.parts:
                assert "DATABASE_URL" not in p.read_text(), p


def test_only_the_identity_file_reads_the_lab_headers():
    for tree in ("start", "solution"):
        for p in (M9 / tree / "app").rglob("*.py"):
            if "tests" not in p.parts and p.name != "identity.py":
                assert "X-Lab-User" not in p.read_text() and "X-Lab-Tenant" not in p.read_text(), p
