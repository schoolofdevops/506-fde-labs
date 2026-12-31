"""Module 11: the check script, the restore points, the recorded answers, the sandbox note routes and the starting gaps. Offline."""
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from mocks.ticketing.testing import running_mock

ROOT = Path(__file__).resolve().parent.parent
M11 = ROOT.parent / "m11"
RECORDINGS = ROOT / "recordings" / "m11"
AUTH = {"Authorization": "Bearer lab-sandbox-token-not-real"}


def probe(code: str, package_root: Path):
    """Run a few lines against one tree's `app` package and return what they print as JSON."""
    full = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.dont_write_bytecode = True\n" + code)
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m11.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m11-actions:") and "make m11-mocks" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m11-actions")


def test_the_start_and_solution_apps_differ_only_where_the_lab_says():
    differing = set()
    for a, b in ((M11 / "start" / "app", M11 / "solution" / "app"), (M11 / "solution" / "app", M11 / "start" / "app")):
        for p in a.rglob("*"):
            q = b / p.relative_to(a)
            if p.is_file() and "__pycache__" not in p.parts and (not q.is_file() or p.read_bytes() != q.read_bytes()):
                differing.add(p.relative_to(a).as_posix())
    assert sorted(differing) == ["actions/approvals.py", "actions/note.py", "actions/tools.py"]


def test_the_start_app_keeps_every_file_of_the_module_10_reference():
    m10 = ROOT.parent / "m10" / "solution" / "app"
    for p in m10.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts:
            assert (M11 / "start" / "app" / p.relative_to(m10)).is_file(), p.relative_to(m10)


def test_the_starting_code_runs_and_allows_what_the_reference_refuses():
    code = ("from datetime import datetime, timezone\n"
            "from app.actions import tools, approvals\n"
            "from app.errors import AppError\n"
            "out = {}\n"
            "try:\n    tools.check_call('get_entitlement', {'ticket_id': 'TKT-48590'}, 'TKT-48213'); out['other_ticket'] = 'run'\n"
            "except tools.ToolRefused:\n    out['other_ticket'] = 'refused'\n"
            "try:\n    approvals.check(None, 'tomas', 'add_note', 'TKT-48213', 'h', datetime.now(timezone.utc)); out['no_approval'] = 'accepted'\n"
            "except AppError as e:\n    out['no_approval'] = e.code\n"
            "print(json.dumps(out))")
    assert probe(code, M11 / "start") == {"other_ticket": "run", "no_approval": "accepted"}
    assert probe(code, M11 / "solution") == {"other_ticket": "refused", "no_approval": "approval_required"}


def test_the_core_start_never_looks_for_a_lost_note_and_the_reference_does():
    assert "return source.find_note(" not in (M11 / "start" / "app" / "actions" / "note.py").read_text()
    assert "return source.find_note(" in (M11 / "solution" / "app" / "actions" / "note.py").read_text()


def test_the_work_files_start_without_the_optional_ones():
    names = lambda tree: sorted(p.name for p in (M11 / tree / "work").iterdir())  # noqa: E731
    assert names("start") == ["mcp_try.py", "note.json", "stale-note.json"]
    assert names("solution") == ["lost_answer.sh", "mcp_server.py", "mcp_try.py", "note.json", "stale-note.json"]
    assert json.loads((M11 / "start" / "work" / "note.json").read_text())["approval_id"] is None


def test_every_recording_has_the_fields_the_endpoint_needs():
    files = sorted(RECORDINGS.glob("*.json"))
    assert len(files) == 7
    for f in files:
        rec = json.loads(f.read_text())
        assert set(rec) == {"task", "ticket_id", "note", "payload", "output", "prompt_tokens", "completion_tokens", "latency_ms"}, f.name
        assert rec["task"] == "choose_lookup" and set(json.loads(rec["output"])) == {"tool", "arguments"}
        assert "fetched_at" not in json.dumps(rec["payload"]) and "Status" not in json.dumps(rec["payload"])
        assert [t["name"] for t in rec["payload"]["tools"]] == ["get_entitlement", "search_articles", "find_past_resolutions"]


def test_one_recording_is_wrong_on_purpose_and_says_so():
    notes = [json.loads(f.read_text())["note"] for f in RECORDINGS.glob("*.json")]
    assert sum(n.startswith("Wrong on purpose") for n in notes) == 1


def test_no_model_name_appears_in_the_app_the_recordings_or_the_work_files():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    for base in (M11 / "start", M11 / "solution", RECORDINGS):
        for p in base.rglob("*"):
            if p.is_file() and p.suffix in (".py", ".json", ".md", ".html", ".sql", ".example", ".sh"):
                assert not any(n in p.read_text().lower() for n in names), p


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_only_the_identity_file_reads_the_lab_headers_and_no_tool_writes(tree):
    for p in (M11 / tree / "app").rglob("*.py"):
        if "tests" not in p.parts and p.name != "identity.py":
            assert "X-Lab-User" not in p.read_text() and "X-Lab-Tenant" not in p.read_text(), p
    tools = (M11 / tree / "app" / "actions" / "tools.py").read_text()
    assert "INSERT" not in tools and "UPDATE" not in tools and "add_note" not in tools


def test_the_message_that_opens_the_lab_names_the_three_conditions():
    text = (ROOT / "packs" / "support" / "messages" / "note-action.md").read_text()
    for part in ("support lead", "exact text", "fifteen minutes", "written once", "on record", "sandbox", "synthetic"):
        assert part in text


# --- the sandbox ticketing API: notes and the lost answer ---------------------------------------------------

def test_sandbox_stores_a_note_and_lists_it_by_its_external_ref(tmp_path):
    with running_mock(log_file=tmp_path / "t.log") as url:
        made = httpx.post(f"{url}/tickets/TKT-48213/notes", json={"body": "one", "author": "tomas", "external_ref": "k-1"}, headers=AUTH)
        httpx.post(f"{url}/tickets/TKT-48213/notes", json={"body": "one", "author": "tomas", "external_ref": "k-1"}, headers=AUTH)
        httpx.post(f"{url}/tickets/TKT-48213/notes", json={"body": "two", "external_ref": "k-2"}, headers=AUTH)
        assert made.status_code == 201 and made.json()["id"] == "NOTE-0001" and made.json()["created_at"].endswith("Z")
        every = httpx.get(f"{url}/tickets/TKT-48213/notes", headers=AUTH).json()["items"]
        k1 = httpx.get(f"{url}/tickets/TKT-48213/notes", params={"external_ref": "k-1"}, headers=AUTH).json()["items"]
        assert [n["id"] for n in every] == ["NOTE-0001", "NOTE-0002", "NOTE-0003"] and len(k1) == 2  # it does not remove duplicates
        httpx.post(f"{url}/_lab/reset")
        assert httpx.get(f"{url}/tickets/TKT-48213/notes", headers=AUTH).json()["items"] == []


def test_sandbox_refuses_a_note_without_a_token_for_an_unknown_ticket_or_with_no_text(tmp_path):
    with running_mock(log_file=tmp_path / "t.log") as url:
        assert httpx.post(f"{url}/tickets/TKT-48213/notes", json={"body": "x"}).status_code == 401
        assert httpx.post(f"{url}/tickets/TKT-00000/notes", json={"body": "x"}, headers=AUTH).status_code == 404
        assert httpx.post(f"{url}/tickets/TKT-48213/notes", json={"body": "  "}, headers=AUTH).status_code == 400


def test_sandbox_drop_next_response_stores_the_note_and_loses_one_answer(tmp_path):
    with running_mock(log_file=tmp_path / "t.log") as url:
        assert httpx.post(f"{url}/_lab/fault", json={"fault": "drop_next_response"}).status_code == 200
        lost = httpx.post(f"{url}/tickets/TKT-48213/notes", json={"body": "x", "external_ref": "k-1"}, headers=AUTH)
        fine = httpx.post(f"{url}/tickets/TKT-48213/notes", json={"body": "y", "external_ref": "k-2"}, headers=AUTH)
        assert (lost.status_code, fine.status_code) == (500, 201)
        assert len(httpx.get(f"{url}/tickets/TKT-48213/notes", headers=AUTH).json()["items"]) == 2
