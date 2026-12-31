"""Module 16: the check script, the restore points, the starting gap and the kit files. Offline, nothing started."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M16 = ROOT.parent / "m16"
M15 = ROOT.parent / "m15"
CHANGED = {"main.py", "settings.py", "clients/ticketing.py", "connector/source.py", "connector/sync.py", "connector/__main__.py",
           "ai/adapter.py", "README.md"}   # module 15 files module 16 edits
ADDED = {"observe/__init__.py", "observe/__main__.py", "observe/tracing.py", "observe/report.py", "observe/rules.py", "observe/privacy.py",
         "observe/meter.py", "tests/test_observe_rules.py", "tests/test_observe_tracing.py", "tests/test_observe_report.py",
         "tests/test_observe_privacy.py", "tests/test_observe_meter.py", "tests/test_observe_page.py", "tests/test_observe_wording.py"}


def probe(code: str, package_root: Path):
    full = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.dont_write_bytecode = True\n" + code)
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m16.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m16-observability:") and "make m16-mocks" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m16-observability")


def test_the_start_and_solution_apps_differ_only_in_the_one_file_the_learner_edits():
    a, b = files(M16 / "start" / "app"), files(M16 / "solution" / "app")
    assert set(a) == set(b)
    assert sorted(k for k in a if a[k] != b[k]) == ["observe/rules.py"]


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_both_apps_keep_every_module_15_file_except_the_ones_this_module_edits(tree):
    base, mine = files(M15 / "solution" / "app"), files(M16 / tree / "app")
    for name, data in base.items():
        assert name in mine, name
        if name not in CHANGED:
            assert mine[name] == data, (tree, name)
    assert set(mine) - set(base) == ADDED


def test_the_starting_rules_say_everything_is_fresh_and_never_alert_and_the_reference_does_not():
    code = ("from datetime import datetime, timedelta, timezone\nfrom app.observe import rules\n"
            "now = datetime(2026, 1, 12, 9, 0, tzinfo=timezone.utc)\n"
            "m = {'requests': 20, 'errors': 0, 'p95_ms': 9000, 'stale': 60, 'synced': 60}\n"
            "a = rules.alert_for(m)\n"
            "print(json.dumps({'old': rules.freshness(now - timedelta(hours=3), now), 'alert': a and a['name']}))")
    assert probe(code, M16 / "start") == {"old": "fresh", "alert": None}
    assert probe(code, M16 / "solution") == {"old": "stale", "alert": "stale-data"}


def test_the_limits_are_numbers_a_reviewer_can_find_in_the_rules_file():
    code = ("from app.observe import rules\n"
            "print(json.dumps([rules.STALE_AFTER_MINUTES, rules.STALE_SHARE_MAX_PCT, rules.AVAILABILITY_MIN_PCT, rules.P95_LIMIT_MS, rules.MIN_REQUESTS]))")
    assert probe(code, M16 / "solution") == [60, 10, 99, 2500, 5]


def test_the_span_attribute_list_holds_no_header_and_no_text_field_and_the_five_boundaries_are_the_outline_s():
    code = ("from app.observe import tracing\nprint(json.dumps({'allowed': sorted(tracing.ALLOWED), 'boundaries': list(tracing.BOUNDARIES)}))")
    got = probe(code, M16 / "solution")
    assert got["boundaries"] == ["browser", "api", "connector", "database", "model"]
    assert not [n for n in got["allowed"] if re.search(r"header|authorization|token|key|body|subject|text", n, re.I)]


def test_tracing_is_off_for_a_directly_built_settings_and_on_by_default_from_the_environment():
    code = ("from app.settings import Settings\n"
            "base = {'TICKETING_BASE_URL': 'http://x:1', 'TICKETING_API_TOKEN': 't'}\n"
            "direct = Settings(ticketing_base_url='http://x', ticketing_api_token='t', log_file=__import__('pathlib').Path('a.log'))\n"
            "on = Settings.from_env(env_file=None, environ=base)\noff = Settings.from_env(env_file=None, environ={**base, 'TRACE_FILE': 'off'})\n"
            "print(json.dumps({'direct': direct.trace_file, 'on': on.trace_file.as_posix().endswith('var/traces.jsonl'), 'off': off.trace_file}))")
    assert probe(code, M16 / "solution") == {"direct": None, "on": True, "off": None}


def test_the_sdk_is_pinned_to_the_version_of_the_api_that_is_already_in_the_lock_file():
    pin = re.search(r'"opentelemetry-sdk==([0-9.]+)"', (ROOT / "pyproject.toml").read_text())
    lock = re.search(r'name = "opentelemetry-api"\nversion = "([0-9.]+)"', (ROOT / "uv.lock").read_text())
    assert pin and lock and pin.group(1) == lock.group(1) == "1.46.2"


def test_the_restore_target_copies_the_dev_and_regression_sets_and_never_the_held_out_set():
    text = (ROOT / "Makefile").read_text()
    block = text.split("restore-m16:")[1].split("restore-m16-solution:")[0]
    assert "../m12/solution/work/dev" in block and "../m12/solution/work/regression" in block and "work/test" not in block
    assert "../m16/start/app" in block and "var/traces.jsonl" in block


def test_the_migrate_target_empties_the_trace_file_and_the_page_target_does_not_turn_release_control_on():
    text = (ROOT / "Makefile").read_text()
    assert "python -m app.observe reset" in text.split("m16-migrate:")[1].split("m16-app:")[0]
    assert "RELEASE_CONTROL" not in text.split("m16-app:")[1].split("m16-test:")[0]


def test_no_model_name_appears_in_the_module_16_files():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    for base in (M16, ROOT / "packs" / "support" / "messages" / "observability.md"):
        for p in ([base] if base.is_file() else base.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".json", ".jsonl", ".md", ".html", ".sql", ".example", ".sh", ".yml"):
                assert not any(n in p.read_text().lower() for n in names), p


def test_the_message_that_opens_the_lab_asks_for_the_four_things():
    text = (ROOT / "packs" / "support" / "messages" / "observability.md").read_text()
    for part in ("show me everything it touched", "how each number is counted", "what I or Kenji have to decide", "never hold a key", "sandbox", "synthetic"):
        assert part in text, part


@pytest.mark.parametrize("target", ["restore-m16:", "restore-m16-solution:", "m16-mocks:", "m16-migrate:", "m16-app:", "m16-test:", "m16-check:"])
def test_the_makefile_has_the_target(target):
    assert any(l.startswith(target) for l in (ROOT / "Makefile").read_text().splitlines())


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_the_lab_headers_are_named_in_identity_py_only(tree):
    app = M16 / tree / "app"
    readers = [p.relative_to(app).as_posix() for p in app.rglob("*.py") if "tests" not in p.parts and "X-Lab" in p.read_text()]
    assert readers == ["identity.py"]


@pytest.mark.parametrize("name", ["checks.json", "optional.checks.json"])
def test_the_checks_files_are_valid_and_every_check_has_a_hint(name):
    data = json.loads((M16 / name).read_text())
    assert data["checks"] and all(c["hint"] and c["run"] and c["assert"] for c in data["checks"])
