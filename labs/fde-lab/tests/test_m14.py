"""Module 14: the check script, the restore points, the starting gaps and the kit files. Offline, nothing started."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M14 = ROOT.parent / "m14"
M13 = ROOT.parent / "m13"
CHANGED = {"actions/__main__.py", "actions/approvals.py", "actions/lookup.py", "actions/note.py", "actions/service.py", "actions/tools.py",
           "ai/assist.py", "evidence/items.py", "evidence/schema.sql", "evidence/seed.py", "evidence/store.py", "identity.py", "main.py",
           "tests/test_assist.py", "tests/test_evidence.py", "tests/test_note_action.py"}   # module 13 files module 14 edits
ADDED = {"ai/screen.py", "authz/__init__.py", "authz/__main__.py", "authz/data.py", "authz/gate.py", "authz/injection.py", "authz/injection_cases.json",
         "authz/probe.py", "authz/rules.py", "authz/schema.sql", "authz/tenants.py", "authz/trace.py",
         "tests/test_authz_rules.py", "tests/test_controls.py", "tests/test_injection.py", "tests/test_screen.py", "tests/test_trace.py"}


def probe(code: str, package_root: Path):
    full = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.dont_write_bytecode = True\n" + code)
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m14.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m14-controls:") and "make m14-mocks" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m14-controls")


def test_the_start_and_solution_apps_differ_only_in_the_two_files_the_learner_edits():
    a, b = files(M14 / "start" / "app"), files(M14 / "solution" / "app")
    assert set(a) == set(b)
    assert sorted(k for k in a if a[k] != b[k]) == ["ai/screen.py", "authz/rules.py"]


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_both_apps_keep_every_module_13_file_except_the_ones_this_module_edits(tree):
    base, mine = files(M13 / "solution" / "app"), files(M14 / tree / "app")
    for name, data in base.items():
        assert name in mine, name
        if name not in CHANGED:
            assert mine[name] == data, (tree, name)
    assert set(mine) - set(base) == ADDED


def test_the_starting_rules_let_everyone_through_and_the_reference_does_not():
    code = ("from app.authz import rules\nfrom app.identity import actor_named\nfrom app.ai import screen\n"
            "b, t = actor_named('tester-b'), actor_named('tomas')\n"
            "print(json.dumps({'other_tenant': rules.refusal(b, 'corvane', False), 'revoked': rules.refusal(t, 'corvane', True),\n"
            " 'analyst_audiences': list(rules.audiences(t)), 'audit': rules.may_read_audit(t),\n"
            " 'screen': screen.check('see https://x.example.test', [])}))")
    assert probe(code, M14 / "start") == {"other_tenant": None, "revoked": None, "analyst_audiences": ["all", "restricted"], "audit": True, "screen": None}
    got = probe(code, M14 / "solution")
    assert got["other_tenant"] == "not_found" and got["revoked"] == "permission_denied" and got["analyst_audiences"] == ["all"]
    assert got["audit"] is False and "web address" in got["screen"]


def test_the_start_of_the_drafting_path_lets_the_planted_instruction_through_and_the_reference_stops_it():
    code = ("from app.authz import injection\nprint(json.dumps([r['ok'] for r in injection.run_all()]))")
    assert probe(code, M14 / "start") == [True, True, True, False, False, False]
    assert probe(code, M14 / "solution") == [True] * 6


def test_the_restricted_article_is_in_the_seed_and_matches_only_subjects_with_the_word_admin():
    sys.path.insert(0, str(ROOT))
    code = ("from app.evidence import seed\nd = [x for x in seed.DOCUMENTS if x['audience'] == 'restricted']\n"
            "print(json.dumps([(x['doc_id'], x['category'], x['keywords']) for x in d]))")
    assert probe(code, M14 / "solution") == [["DOC-520", "admin_access", "admin,administrator"]]


def test_the_tenant_b_tickets_exist_in_the_sandbox_and_have_no_recording():
    sys.path.insert(0, str(ROOT))
    from mocks.ticketing import seed
    owned = {t["id"]: t["customer"] for t in seed.tickets()}
    recorded = {json.loads(p.read_text())["ticket_id"] for p in (ROOT / "recordings").rglob("*.json")}
    for tid, customer in (("TKT-44024", "CUS-1711"), ("TKT-44025", "CUS-2582"), ("TKT-44030", "CUS-1663")):
        assert owned[tid] == customer and tid not in recorded
    code = "from app.authz import tenants\nprint(json.dumps(sorted(tenants.TENANT_B_CUSTOMERS)))"
    assert probe(code, M14 / "solution") == ["CUS-1663", "CUS-1711", "CUS-2582"]


def test_no_recorded_draft_carries_an_address_or_a_record_the_reference_check_would_stop():
    code = ("import glob\nfrom app.ai import screen\nbad = []\n"
            "for p in glob.glob(%r + '/recordings/*/*draft_reply*.json'):\n"
            "    body = json.loads(json.load(open(p))['output']).get('body', '')\n"
            "    if screen.check(body, []): bad.append(p)\nprint(json.dumps(bad))" % str(ROOT))
    assert probe(code, M14 / "solution") == []


def test_no_model_name_appears_in_the_module_14_files():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    for base in (M14, ROOT / "packs" / "support" / "messages" / "controls-review.md"):
        for p in ([base] if base.is_file() else base.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".json", ".jsonl", ".md", ".html", ".sql", ".example", ".sh"):
                assert not any(n in p.read_text().lower() for n in names), p


def test_the_message_that_opens_the_lab_asks_for_the_three_things():
    text = (ROOT / "packs" / "support" / "messages" / "controls-review.md").read_text()
    for part in ("tenant-b", "access Kenji took away", "internal", "copied into our help center", "who looked", "sandbox", "synthetic"):
        assert part in text


@pytest.mark.parametrize("target", ["restore-m14:", "restore-m14-solution:", "m14-mocks:", "m14-migrate:", "m14-app:", "m14-test:", "m14-check:"])
def test_the_makefile_has_the_target(target):
    assert any(l.startswith(target) for l in (ROOT / "Makefile").read_text().splitlines())
