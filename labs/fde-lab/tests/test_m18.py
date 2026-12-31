"""Module 18: the check script, the restore points, the starting gap, the observation file and the kit files. Offline, nothing started."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M18 = ROOT.parent / "m18"
M17 = ROOT.parent / "m17"
CHANGED = {"main.py", "settings.py", "identity.py", "README.md"}   # module 17 files module 18 edits
ADDED = {"adoption/__init__.py", "adoption/__main__.py", "adoption/layout.py", "adoption/report.py", "adoption/rules.py", "adoption/schema.sql",
         "adoption/sessions.json", "adoption/store.py", "tests/test_adoption_rules.py", "tests/test_adoption_layout.py",
         "tests/test_adoption_report.py", "tests/test_adoption_page.py"}
KINDS = ("rollout-plan", "escalation-reply")
DRILL = ("incident-initial", "incident-recovery", "pir")


def probe(code: str, package_root: Path):
    full = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.dont_write_bytecode = True\n" + code)
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m18.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m18-adoption:") and "make m18-mocks" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m18-adoption")


def test_the_start_and_solution_apps_differ_only_in_the_one_file_the_learner_writes():
    a, b = files(M18 / "start" / "app"), files(M18 / "solution" / "app")
    assert set(a) == set(b)
    assert sorted(k for k in a if a[k] != b[k]) == ["adoption/rules.py"]


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_both_apps_keep_every_module_17_file_except_the_ones_this_module_edits(tree):
    base, mine = files(M17 / "solution" / "app"), files(M18 / tree / "app")
    for name, data in base.items():
        assert name in mine, name
        if name not in CHANGED:
            assert mine[name] == data, (tree, name)
    assert set(mine) - set(base) == ADDED


def test_the_starting_rule_calls_every_session_used_and_the_reference_sorts_them():
    code = ("from app.adoption import rules\n"
            "offered = [{'t_s': 0, 'event': 'opened', 'draft_offered': True}]\n"
            "none = [{'t_s': 0, 'event': 'opened', 'draft_offered': False}]\n"
            "typed = offered + [{'t_s': 9, 'event': 'typed'}]\n"
            "print(json.dumps([rules.classify(none), rules.classify(typed), rules.classify(offered)]))")
    assert probe(code, M18 / "start") == ["used", "used", "used"]
    assert probe(code, M18 / "solution") == ["not_eligible", "placement", "placement"]


def test_the_rewrite_limit_is_half_in_both_trees():
    code = "from app.adoption import rules\nprint(json.dumps(rules.REWRITE_PCT))"
    assert probe(code, M18 / "start") == probe(code, M18 / "solution") == 50


def test_the_placement_setting_defaults_to_the_page_as_it_was_and_is_read_from_the_environment():
    code = ("from app.settings import Settings\n"
            "base = {'TICKETING_BASE_URL': 'http://x:1', 'TICKETING_API_TOKEN': 't'}\n"
            "direct = Settings(ticketing_base_url='http://x', ticketing_api_token='t', log_file=__import__('pathlib').Path('a.log'))\n"
            "print(json.dumps([direct.assist_placement, Settings.from_env(env_file=None, environ=base).assist_placement,"
            " Settings.from_env(env_file=None, environ={**base, 'ASSIST_PLACEMENT': 'before_note'}).assist_placement]))")
    assert probe(code, M18 / "solution") == ["after_note", "after_note", "before_note"]


def test_the_default_block_order_joins_the_blocks_exactly_as_the_page_did_before():
    code = ("from app.adoption import layout\n"
            "b = {'ticket': 'T', 'evidence': 'E', 'note': 'N', 'assist': 'A'}\n"
            "print(json.dumps([layout.compose('after_note', b), layout.compose('before_note', b)]))")
    assert probe(code, M18 / "solution") == ["TENA", "TEAN"]


def test_the_observation_is_loaded_for_analysts_the_application_knows():
    obs = json.loads((M18 / "solution" / "app" / "adoption" / "sessions.json").read_text())
    code = "from app.identity import PRINCIPALS\nprint(json.dumps({k: v for k, v in PRINCIPALS.items()}))"
    known = probe(code, M18 / "solution")
    assert set(obs["analysts"]) == {"tomas", "meera", "joel"}
    for name in obs["analysts"]:
        assert known[name] == ["corvane", "analyst", "user"]
    assert {s["analyst"] for s in obs["sessions"]} == set(obs["analysts"]) and len(obs["sessions"]) == 21
    assert {s["assist"] for s in obs["sessions"]} == {"draft", "none"}


def test_no_session_event_carries_a_clock_value():
    obs = json.loads((M18 / "solution" / "app" / "adoption" / "sessions.json").read_text())
    for s in obs["sessions"]:
        for e in s["events"]:
            assert isinstance(e[0], int) and 0 <= e[0] < 1000, s


def test_the_restore_target_copies_the_dev_and_regression_sets_and_never_the_held_out_set():
    text = (ROOT / "Makefile").read_text()
    block = text.split("restore-m18:")[1].split("restore-m18-solution:")[0]
    assert "../m12/solution/work/dev" in block and "../m12/solution/work/regression" in block and "work/test" not in block
    assert "../m18/start/app" in block and "var/traces.jsonl" in block
    for kind in KINDS + DRILL:
        assert f"deliverables/support/{kind}.md" in block


def test_the_migrate_target_creates_the_table_and_empties_the_trace_file_and_the_page_target_turns_release_control_on():
    text = (ROOT / "Makefile").read_text()
    migrate = text.split("m18-migrate:")[1].split("m18-app:")[0]
    assert "python -m app.adoption migrate" in migrate and "python -m app.observe reset" in migrate and "python -m app.release migrate" in migrate
    assert "RELEASE_CONTROL=$${RELEASE_CONTROL:-on}" in text.split("m18-app:")[1].split("m18-test:")[0]


def test_no_model_name_appears_in_the_module_18_files():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    bases = [M18, ROOT / "packs" / "support" / "messages" / "adoption.md", ROOT / "packs" / "support" / "messages" / "escalation.md"]
    bases += [ROOT / "packs" / "support" / "docs" / f"{k}.spec.json" for k in KINDS]
    for base in bases:
        for p in ([base] if base.is_file() else base.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".json", ".jsonl", ".md", ".html", ".sql", ".example", ".sh", ".yml"):
                assert not any(n in p.read_text().lower() for n in names), p


def test_the_message_that_opens_the_lab_asks_for_the_three_things():
    text = (ROOT / "packs" / "support" / "messages" / "adoption.md").read_text()
    for part in ("First, what is going on", "Second, one change to try", "Third, a narrower rollout", "sandbox", "synthetic"):
        assert part in text, part


def test_the_escalation_message_asks_for_a_reply_that_does_not_point_at_the_team():
    text = (ROOT / "packs" / "support" / "messages" / "escalation.md").read_text()
    for part in ("without pointing at my team", "numbers from your report", "One named owner", "synthetic"):
        assert part in text, part


@pytest.mark.parametrize("kind", KINDS)
def test_each_document_kind_has_a_spec_that_forbids_blame_wording_and_wording_aimed_at_the_team(kind):
    spec = json.loads((ROOT / "packs" / "support" / "docs" / f"{kind}.spec.json").read_text())
    assert spec["kind"] == kind and spec["fields"] and all(f["label"] and (f.get("hint") or f.get("choices")) for f in spec["fields"])
    patterns = [rule["pattern"] for rule in spec["forbid"]]
    assert any(re.search("careless", p) for p in patterns) and any(re.search("resist", p) for p in patterns)


def test_the_plan_asks_for_the_diagnosis_the_change_the_result_the_scope_an_owner_and_a_date():
    labels = [f["label"] for f in json.loads((ROOT / "packs" / "support" / "docs" / "rollout-plan.spec.json").read_text())["fields"]]
    for want in ("Diagnosis", "Evidence", "Change tested", "Result", "Narrower scope", "Owner", "Review date"):
        assert want in labels


@pytest.mark.parametrize("kind", KINDS)
def test_the_reference_documents_pass_their_checks_and_blame_wording_fails(kind):
    from fieldkit import docs
    text = (M18 / "solution" / "deliverables" / "support" / f"{kind}.md").read_text()
    spec = docs.load_spec("support", kind)
    assert docs.check_text(spec, text).ok
    assert not docs.check_text(spec, text + "\nThe analyst was careless.\n").ok
    assert not docs.check_text(spec, text + "\nThe analysts refuse to use it.\n").ok
    assert docs.check_text(spec, text + "\nA blameless review.\n").ok


@pytest.mark.parametrize("kind", DRILL)
def test_the_drill_documents_pass_their_checks(kind):
    from fieldkit import docs
    text = (M18 / "solution" / "deliverables" / "support" / f"{kind}.md").read_text()
    assert docs.check_text(docs.load_spec("support", kind), text).ok


def test_the_reference_plan_quotes_counts_that_the_report_prints():
    text = (M18 / "solution" / "deliverables" / "support" / "rollout-plan.md").read_text()
    pairs = re.findall(r"(\d+) of (\d+)", text)
    assert len(pairs) >= 4 and all(int(a) <= int(b) <= 21 for a, b in pairs)


def test_the_drill_review_names_a_regression_test_that_exists():
    text = (M18 / "solution" / "deliverables" / "support" / "pir.md").read_text()
    path, func = re.search(r"(app/tests/test_\w+\.py)::(test_\w+)", text).groups()
    assert f"def {func}(" in (M18 / "solution" / path).read_text()


@pytest.mark.parametrize("target", ["restore-m18:", "restore-m18-solution:", "m18-mocks:", "m18-migrate:", "m18-app:", "m18-test:", "m18-check:"])
def test_the_makefile_has_the_target(target):
    assert any(l.startswith(target) for l in (ROOT / "Makefile").read_text().splitlines())


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_the_lab_headers_are_named_in_identity_py_only(tree):
    app = M18 / tree / "app"
    readers = [p.relative_to(app).as_posix() for p in app.rglob("*.py") if "tests" not in p.parts and "X-Lab" in p.read_text()]
    assert readers == ["identity.py"]


@pytest.mark.parametrize("name", ["checks.json", "optional.checks.json"])
def test_the_checks_files_are_valid_and_every_check_has_a_hint(name):
    data = json.loads((M18 / name).read_text())
    assert data["checks"] and all(c["hint"] and c["run"] and c["assert"] for c in data["checks"])


def test_the_failure_hints_name_counts_in_a_sentence_not_a_raw_dict_or_a_tuple():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import check_m18
    finally:
        sys.path.remove(str(ROOT / "scripts"))
    assert check_m18.of([5, 9]) == "5 of 9" and check_m18.of(None) == "nothing counted"
    text = check_m18.named({"used": 2, "not_eligible": 12})
    assert text == "2 used, 12 not eligible" and "{" not in text and "'" not in text
