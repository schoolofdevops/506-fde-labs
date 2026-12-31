"""Module 17: the check script, the restore points, the starting gap, the sandbox's 429 switch and the kit files. Offline, nothing started
except the sandbox ticketing API on a free port for the switch tests."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from mocks.ticketing.testing import running_mock

ROOT = Path(__file__).resolve().parent.parent
M17 = ROOT.parent / "m17"
M16 = ROOT.parent / "m16"
CHANGED = {"main.py", "settings.py", "observe/tracing.py", "connector/store.py", "connector/sync.py", "README.md"}   # module 16 files module 17 edits
ADDED = {"incident/__init__.py", "incident/__main__.py", "incident/age.py", "incident/health.py", "incident/rules.py", "incident/timeline.py",
         "templates/assist_stale.html", "tests/test_incident_rules.py", "tests/test_incident_timeline.py", "tests/test_incident_health.py",
         "tests/test_incident_page.py"}
KINDS = ("incident-initial", "incident-recovery", "pir")
TOKEN = "lab-sandbox-token-not-real"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def probe(code: str, package_root: Path):
    full = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.dont_write_bytecode = True\n" + code)
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m17.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


@pytest.fixture
def api(tmp_path):
    with running_mock(log_file=tmp_path / "ticketing.log") as url:
        yield httpx.Client(base_url=url, headers=AUTH)


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m17-incident:") and "make m17-mocks" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m17-incident")


def test_the_start_and_solution_apps_differ_only_in_the_two_files_the_learner_writes():
    a, b = files(M17 / "start" / "app"), files(M17 / "solution" / "app")
    assert set(a) == set(b)
    assert sorted(k for k in a if a[k] != b[k]) == ["incident/health.py", "incident/rules.py"]


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_both_apps_keep_every_module_16_file_except_the_ones_this_module_edits(tree):
    base, mine = files(M16 / "solution" / "app"), files(M17 / tree / "app")
    for name, data in base.items():
        assert name in mine, name
        if name not in CHANGED:
            assert mine[name] == data, (tree, name)
    assert set(mine) - set(base) == ADDED


def test_the_starting_rules_say_yes_to_every_draft_and_find_no_ticket_and_the_reference_does_not():
    code = ("from app.incident import rules\n"
            "spans = [{'name': 'assist', 'boundary': 'api', 'attrs': {'fde.ticket_id': 'TKT-1', 'fde.copy_age_minutes': 180, 'fde.ai.decision': 'draft'}}]\n"
            "print(json.dumps({'old': rules.may_draft(180, 60), 'unknown': rules.may_draft(None, 60), 'edge': rules.may_draft(60, 60), 'affected': rules.affected_tickets(spans, 60)}))")
    assert probe(code, M17 / "start") == {"old": True, "unknown": True, "edge": True, "affected": []}
    assert probe(code, M17 / "solution") == {"old": False, "unknown": False, "edge": True, "affected": ["TKT-1"]}


def test_the_starting_health_verdict_always_says_ok_and_the_reference_does_not():
    code = "from app.incident import health\nprint(json.dumps([health.verdict(181, 60), health.verdict(None, 60), health.verdict(60, 60)]))"
    assert probe(code, M17 / "start") == ["ok", "ok", "ok"]
    assert probe(code, M17 / "solution") == ["degraded", "degraded", "ok"]


def test_the_limit_is_the_one_the_stale_data_alert_already_uses():
    code = "from app.incident import rules\nfrom app.observe import rules as o\nprint(json.dumps([o.STALE_AFTER_MINUTES, rules.STALE_AFTER_MINUTES]))"
    assert probe(code, M17 / "solution") == [60, 60]


def test_the_two_new_span_attributes_are_not_header_or_text_names():
    code = "from app.observe import tracing\nprint(json.dumps(sorted(tracing.ALLOWED)))"
    got = probe(code, M17 / "solution")
    assert {"fde.copy_age_minutes", "fde.draft.blocked"} <= set(got)
    assert not [n for n in got if re.search(r"header|authorization|token|key|body|subject|text", n, re.I)]


def test_the_stale_copy_limit_is_off_for_a_directly_built_settings_and_60_from_the_environment():
    code = ("from app.settings import Settings\n"
            "base = {'TICKETING_BASE_URL': 'http://x:1', 'TICKETING_API_TOKEN': 't'}\n"
            "direct = Settings(ticketing_base_url='http://x', ticketing_api_token='t', log_file=__import__('pathlib').Path('a.log'))\n"
            "print(json.dumps([direct.stale_copy_limit_minutes, Settings.from_env(env_file=None, environ=base).stale_copy_limit_minutes,"
            " Settings.from_env(env_file=None, environ={**base, 'STALE_COPY_LIMIT_MINUTES': 'off'}).stale_copy_limit_minutes,"
            " direct.health_checks_data]))")
    assert probe(code, M17 / "solution") == [None, 60, None, False]


def test_the_sandbox_throttle_answers_429_to_the_list_read_only_and_switches_off_again(api):
    assert api.get("/tickets", params={"limit": 1}).status_code == 200
    assert api.post("/_lab/throttle", json={"on": True}).json() == {"status": "ok", "throttle": True}
    for _ in range(3):  # not once: until it is switched off
        r = api.get("/tickets", params={"limit": 1})
        assert r.status_code == 429 and r.headers["Retry-After"] == "1"
    assert api.get("/tickets/TKT-48213").status_code == 200  # a single ticket is not throttled
    assert api.get("/health").status_code == 200
    assert api.post("/_lab/throttle", json={"on": False}).status_code == 200
    assert api.get("/tickets", params={"limit": 1}).status_code == 200


def test_the_sandbox_reset_clears_the_throttle_and_a_bad_body_is_refused(api):
    api.post("/_lab/throttle", json={"on": True})
    assert api.post("/_lab/throttle", json={"on": "yes"}).status_code == 400
    assert api.post("/_lab/reset").status_code == 200
    assert api.get("/tickets", params={"limit": 1}).status_code == 200


def test_the_existing_rate_limit_fault_still_answers_once(api):
    api.post("/_lab/fault", json={"fault": "rate_limit"})
    assert api.get("/tickets", params={"limit": 1}).status_code == 429
    assert api.get("/tickets", params={"limit": 1}).status_code == 200


def test_the_restore_target_copies_the_dev_and_regression_sets_and_never_the_held_out_set():
    text = (ROOT / "Makefile").read_text()
    block = text.split("restore-m17:")[1].split("restore-m17-solution:")[0]
    assert "../m12/solution/work/dev" in block and "../m12/solution/work/regression" in block and "work/test" not in block
    assert "../m17/start/app" in block and "var/traces.jsonl" in block
    for kind in KINDS:
        assert f"deliverables/support/{kind}.md" in block


def test_the_migrate_target_empties_the_trace_file_and_the_page_target_does_not_turn_release_control_on():
    text = (ROOT / "Makefile").read_text()
    assert "python -m app.observe reset" in text.split("m17-migrate:")[1].split("m17-app:")[0]
    assert "RELEASE_CONTROL" not in text.split("m17-app:")[1].split("m17-test:")[0]


def test_no_model_name_appears_in_the_module_17_files():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    bases = [M17, ROOT / "packs" / "support" / "messages" / "incident.md"] + [ROOT / "packs" / "support" / "docs" / f"{k}.spec.json" for k in KINDS]
    for base in bases:
        for p in ([base] if base.is_file() else base.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".json", ".jsonl", ".md", ".html", ".sql", ".example", ".sh", ".yml"):
                assert not any(n in p.read_text().lower() for n in names), p


def test_the_message_that_opens_the_lab_asks_for_the_four_things():
    text = (ROOT / "packs" / "support" / "messages" / "incident.md").read_text()
    for part in ("First, a timeline", "Second, which tickets", "Third, a way to stop it", "one owner for each follow-up", "sandbox", "synthetic"):
        assert part in text, part


@pytest.mark.parametrize("kind", KINDS)
def test_each_document_kind_has_a_spec_that_forbids_blame_wording(kind):
    spec = json.loads((ROOT / "packs" / "support" / "docs" / f"{kind}.spec.json").read_text())
    assert spec["kind"] == kind and spec["fields"] and all(f["label"] and (f.get("hint") or f.get("choices")) for f in spec["fields"])
    assert any(re.search(r"careless", rule["pattern"]) for rule in spec["forbid"])


def test_the_review_asks_for_an_owner_and_a_regression_test():
    spec = json.loads((ROOT / "packs" / "support" / "docs" / "pir.spec.json").read_text())
    labels = [f["label"] for f in spec["fields"]]
    assert "Owner" in labels and "Regression test" in labels and "Timeline" in labels


@pytest.mark.parametrize("kind", KINDS)
def test_the_reference_documents_pass_their_checks_and_a_blame_word_fails(kind):
    from fieldkit import docs
    text = (M17 / "solution" / "deliverables" / "support" / f"{kind}.md").read_text()
    spec = docs.load_spec("support", kind)
    assert docs.check_text(spec, text).ok
    assert not docs.check_text(spec, text + "\nThe analyst was careless.\n").ok
    assert docs.check_text(spec, text + "\nA blameless review.\n").ok  # the word blameless is not blame wording


def test_the_reference_review_names_a_regression_test_that_exists():
    text = (M17 / "solution" / "deliverables" / "support" / "pir.md").read_text()
    path, func = re.search(r"(app/tests/test_\w+\.py)::(test_\w+)", text).groups()
    assert f"def {func}(" in (M17 / "solution" / path).read_text()


@pytest.mark.parametrize("target", ["restore-m17:", "restore-m17-solution:", "m17-mocks:", "m17-migrate:", "m17-app:", "m17-test:", "m17-check:"])
def test_the_makefile_has_the_target(target):
    assert any(l.startswith(target) for l in (ROOT / "Makefile").read_text().splitlines())


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_the_lab_headers_are_named_in_identity_py_only(tree):
    app = M17 / tree / "app"
    readers = [p.relative_to(app).as_posix() for p in app.rglob("*.py") if "tests" not in p.parts and "X-Lab" in p.read_text()]
    assert readers == ["identity.py"]


@pytest.mark.parametrize("name", ["checks.json", "optional.checks.json"])
def test_the_checks_files_are_valid_and_every_check_has_a_hint(name):
    data = json.loads((M17 / name).read_text())
    assert data["checks"] and all(c["hint"] and c["run"] and c["assert"] for c in data["checks"])
