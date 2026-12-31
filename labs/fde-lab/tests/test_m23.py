"""Module 23: the check script, the restore points, the practice ERP, customer pack three, the reference documents and the kit files. Offline, nothing started."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fieldkit import docs, interview
from mocks.erp import app as erp_app
from mocks.erp import seed

ROOT = Path(__file__).resolve().parent.parent
M23 = ROOT.parent / "m23"
M22 = ROOT.parent / "m22"
PACK = ROOT / "packs" / "purchasing"
REF = M23 / "solution" / "deliverables" / "purchasing"
CHANGED = {"README.md"}   # module 22 files module 23 edits
ADDED = {"practical/__init__.py", "practical/__main__.py", "practical/accept.py", "practical/plan.py", "practical/score.py", "practical/measures.py",
         "practical/data.py", "practical/erp.template.toml", "tests/test_practical_accept.py", "tests/test_practical_plan.py",
         "tests/test_practical_measures.py", "tests/test_practical_score.py", "tests/test_practical_contract.py"}
AUTH = {"Authorization": f"Bearer {erp_app.TOKEN}"}


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.name != ".env"}


def run_check(*args, ports="erp=1", root=None):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m23.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


@pytest.fixture
def client():
    return TestClient(erp_app.create_app())


# --- the check script ----------------------------------------------------------------------------------------

def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1] == "SKIP m23-capstone: not running: erp (start it with: make m23-mocks)"


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m23-capstone")


def test_the_refusals_check_passes_on_the_reference_files_with_nothing_running(tmp_path):
    shutil.copytree(M23 / "solution" / "app", tmp_path / "app")
    shutil.copytree(M23 / "solution" / "deliverables", tmp_path / "deliverables")
    shutil.copytree(PACK, tmp_path / "packs" / "purchasing")
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"]}
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m23.py"), "refusals", "--root", str(tmp_path)], capture_output=True, text=True, env=env, cwd=ROOT)
    assert p.returncode == 0 and p.stdout.strip().splitlines()[-1] == "PASS m23-refusals", p.stdout


# --- the two app trees -----------------------------------------------------------------------------------------

def test_the_start_and_solution_apps_are_identical_because_the_learner_writes_no_code():
    a, b = files(M23 / "start" / "app"), files(M23 / "solution" / "app")
    assert a == b


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_both_apps_keep_every_module_22_file_except_the_one_this_module_edits(tree):
    base, mine = files(M22 / "solution" / "app"), files(M23 / tree / "app")
    for name, data in base.items():
        assert name in mine, name
        if name not in CHANGED:
            assert mine[name] == data, (tree, name)
    assert set(mine) - set(base) == ADDED


def test_the_third_profile_starter_has_16_blanks_and_the_reference_profile_has_none():
    code = ("from pathlib import Path\nfrom app.reuse import profile\n"
            f"t = profile.read_dict(Path({str(M23 / 'solution' / 'app' / 'practical' / 'erp.template.toml')!r}))\n"
            f"r = profile.read_dict(Path({str(REF / 'profiles' / 'erp.toml')!r}))\n"
            "print(json.dumps([len(profile.problems(t)), len(profile.problems(r))]))")
    full = f"import sys, json; sys.path.insert(0, {str(M23 / 'solution')!r}); sys.dont_write_bytecode = True\n" + code
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True, cwd=ROOT)
    assert p.returncode == 0 and json.loads(p.stdout) == [16, 0], p.stderr


# --- the practice ERP --------------------------------------------------------------------------------------------

def test_the_erp_needs_a_token_for_data_and_none_for_health(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/items").status_code == 401
    assert client.get("/items", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_the_erp_pages_purchase_orders_25_at_a_time_and_ends_with_no_cursor(client):
    first = client.get("/purchase-orders", headers=AUTH).json()
    assert len(first["items"]) == 25 and first["next_cursor"] == "c25"
    second = client.get("/purchase-orders?cursor=c25", headers=AUTH).json()
    assert len(second["items"]) == 10 and second["next_cursor"] is None


def test_the_erp_never_takes_a_purchase(client):
    r = client.post("/purchase-orders", headers=AUTH, json={"item_id": "ITM-0101", "qty": 1})
    assert r.status_code == 405 and r.json()["detail"] == "read_only"


def test_one_rate_limit_answers_429_with_retry_after_once(client):
    client.post("/_lab/fault", json={"fault": "rate_limit"})
    r = client.get("/purchase-orders", headers=AUTH)
    assert r.status_code == 429 and r.headers["Retry-After"] == "1"
    assert client.get("/purchase-orders", headers=AUTH).status_code == 200


def test_the_changed_feed_sends_quantity_instead_of_qty_until_it_is_switched_off(client):
    client.post("/_lab/fault", json={"fault": "schema_change"})
    row = client.get("/purchase-orders", headers=AUTH).json()["items"][0]
    assert "quantity" in row and "qty" not in row
    client.post("/_lab/fault", json={"fault": "off"})
    assert "qty" in client.get("/purchase-orders", headers=AUTH).json()["items"][0]


def test_an_unknown_fault_is_refused(client):
    assert client.post("/_lab/fault", json={"fault": "drop_next_response"}).status_code == 400


def test_the_erp_serves_the_seed(client):
    rows = []
    cursor = ""
    while True:
        body = client.get("/inventory-snapshots?limit=25" + cursor, headers=AUTH).json()
        rows += body["items"]
        if not body["next_cursor"]:
            break
        cursor = "&cursor=" + body["next_cursor"]
    assert rows == seed.snapshots()


def test_mocks_run_knows_the_erp_on_8612():
    from mocks import run
    assert run.PORTS["erp"] == 8612


# --- customer pack three --------------------------------------------------------------------------------------

def test_the_kickoff_message_asks_for_three_things_and_does_not_mention_units():
    text = (PACK / "messages" / "kickoff.md").read_text(encoding="utf-8")
    assert "First, a first interview" in text and "Second, one decision chosen" in text and "Third, a plan for the twelve hours" in text
    assert "case" not in text.lower() and "piece" not in text.lower() and "unit" not in text.lower()


def test_the_transcript_holds_every_fact_of_both_cards():
    transcript = (PACK / "transcripts" / "first-meeting.md").read_text(encoding="utf-8")
    for person in ("imran", "dmitri"):
        for fact in json.loads((PACK / "people" / f"{person}.json").read_text(encoding="utf-8"))["facts"]:
            assert fact["answer"] in transcript, fact["id"]


def test_an_interview_reveals_exactly_the_facts_its_questions_ask_for(tmp_path, monkeypatch):
    shutil.copytree(PACK, tmp_path / "packs" / "purchasing")
    monkeypatch.setenv("FDE_LAB_ROOT", str(tmp_path))
    monkeypatch.setenv("FDE_NOW", "2026-12-14T06:00:00Z")
    wanted = [("How is it going?", []), ("What decision costs you the most?", ["decision"]),
              ("What unit do you count quantities in when you order?", ["units"]), ("What is your spending limit?", ["budget"]),
              ("What would convince you it works?", ["success"]), ("Can supplier price lists be shared with an outside service?", ["data_rule"])]
    for question, ids in wanted:
        assert interview.answer("purchasing", "imran", question)[1] == ids, question
        interview.ask("purchasing", "imran", question)
    assert interview.revealed_so_far("purchasing") == {"decision", "units", "budget", "success", "data_rule"}


def test_the_reference_documents_pass_their_checks_and_a_promise_is_refused_by_the_document_check():
    for kind, name in (("acceptance-test", "acceptance-test.md"), ("plan-12h", "plan-12h.md"), ("self-assessment", "self-assessment.md")):
        spec = json.loads((PACK / "docs" / f"{kind}.spec.json").read_text(encoding="utf-8"))
        res = docs.check_text(spec, (REF / name).read_text(encoding="utf-8"))
        assert res.ok, (kind, res.problems)
    spec = json.loads((PACK / "docs" / "acceptance-test.spec.json").read_text(encoding="utf-8"))
    reference = (REF / "acceptance-test.md").read_text(encoding="utf-8")
    assert docs.check_text(spec, reference + "\nThis will eliminate stockouts.\n").ok is False


def test_the_templates_the_doc_command_writes_have_every_section_of_their_spec(tmp_path, monkeypatch):
    shutil.copytree(PACK, tmp_path / "packs" / "purchasing")
    monkeypatch.setenv("FDE_LAB_ROOT", str(tmp_path))
    for kind in ("acceptance-test", "plan-12h", "self-assessment"):
        where = docs.new_document("purchasing", kind)
        text = (tmp_path / where).read_text(encoding="utf-8")
        for f in json.loads((PACK / "docs" / f"{kind}.spec.json").read_text(encoding="utf-8"))["fields"]:
            assert f"## {f['label']}" in text, (kind, f["label"])


def test_the_rules_file_names_the_two_measures_the_page_prints():
    rules = json.loads((PACK / "docs" / "practical.rules.json").read_text(encoding="utf-8"))
    assert rules["measures"] == ["stockout item-days", "expedited purchase orders"] and rules["budget_figure"] == 400000


def test_the_scoring_checklist_adds_to_100_with_an_80_pass_mark():
    s = json.loads((PACK / "docs" / "scoring.json").read_text(encoding="utf-8"))
    assert sum(c["points"] for c in s["competencies"]) == 100 and s["pass_mark"] == 80 and len(s["corrections"]) == 4


# --- the kit files ---------------------------------------------------------------------------------------------------

def test_the_makefile_has_the_five_module_23_targets_and_restore_removes_the_learner_files():
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in ("restore-m23:", "restore-m23-solution:", "m23-mocks:", "m23-test:", "m23-check:"):
        assert target in text, target
    restore = text.split("restore-m23:")[1].split("restore-m23-solution:")[0]
    assert "cp -R ../m23/start/app app" in restore and "rm -rf deliverables/purchasing" in restore
    assert "mocks.run erp" in text.split("m23-mocks:")[1].split("m23-test:")[0]
    assert "scripts/check_m23.py core" in text.split("m23-check:")[1]


def test_the_run_scripts_parse_and_the_check_lists_match_the_page_plan():
    for sh in ("run_check.sh", "services.sh", "tools/cloud_run.sh"):
        assert subprocess.run(["bash", "-n", str(M23 / sh)], capture_output=True).returncode == 0, sh
    core = json.loads((M23 / "checks.json").read_text(encoding="utf-8"))["checks"]
    optional = json.loads((M23 / "optional.checks.json").read_text(encoding="utf-8"))["checks"]
    assert (len(core), len(optional)) == (10, 2) and all(c.get("hint") for c in core + optional)
