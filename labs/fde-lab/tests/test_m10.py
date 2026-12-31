"""Module 10: the check script, the restore points, the recorded answers and the starting gaps. Offline."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M10 = ROOT.parent / "m10"
RECORDINGS = ROOT / "recordings" / "m10"


def load(path: Path, name: str, package_root: Path):
    """Import one file of a tree as part of its own `app` package, so its relative imports work."""
    code = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.dont_write_bytecode = True\n"
            f"{name}")
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m10.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m10-assist:") and "make m10-mocks" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m10-assist")


def test_the_start_and_solution_apps_differ_only_where_the_lab_says():
    differing = set()
    for a, b in ((M10 / "start" / "app", M10 / "solution" / "app"), (M10 / "solution" / "app", M10 / "start" / "app")):
        for p in a.rglob("*"):
            q = b / p.relative_to(a)
            if p.is_file() and "__pycache__" not in p.parts and (not q.is_file() or p.read_bytes() != q.read_bytes()):
                differing.add(p.relative_to(a).as_posix())
    assert sorted(differing) == ["ai/policy.py", "ai/schema.py", "tests/test_governing.py"]


def test_the_start_app_keeps_every_file_of_the_module_9_reference():
    m9 = ROOT.parent / "m9" / "solution" / "app"
    for p in m9.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts:
            assert (M10 / "start" / "app" / p.relative_to(m9)).is_file(), p.relative_to(m9)


def test_the_starting_checks_trust_the_model_and_the_reference_does_not():
    probe = ("from app.ai import schema, policy\n"
             "bad = json.dumps({'category': 'export_scheduling', 'confidence': 0.97, 'decision': 'draft', 'evidence': []})\n"
             "out = {}\n"
             "try:\n    out['category'] = schema.parse_classification(bad, set()).category\n"
             "except schema.OutputInvalid:\n    out['category'] = 'refused'\n"
             "try:\n    schema.parse_draft(json.dumps({'body': 'x [ev-documents-7]', 'citations': ['ev-documents-7']}), {'ev-documents-1'}); out['draft'] = 'accepted'\n"
             "except schema.OutputInvalid:\n    out['draft'] = 'refused'\n"
             "i = lambda id, a, d: {'id': id, 'authority': a, 'effective_date': d, 'topic': 't'}\n"
             "r = policy.governing([i('p', 'policy', '2026-01-01'), i('r', 'past_resolution', '2026-10-01')])\n"
             "out['in_use'] = [x['id'] for x in r.in_use]\n"
             "out['enough'] = policy.enough_evidence([{'authority': None}])\n"
             "print(json.dumps(out))")
    assert load(None, probe, M10 / "start") == {"category": "export_scheduling", "draft": "accepted", "in_use": ["p", "r"], "enough": True}
    assert load(None, probe, M10 / "solution") == {"category": "refused", "draft": "refused", "in_use": ["p"], "enough": False}


def test_every_recording_has_the_fields_the_endpoint_needs_and_says_it_is_synthetic_work():
    files = sorted(RECORDINGS.glob("*.json"))
    assert len(files) == 18
    for f in files:
        rec = json.loads(f.read_text())
        assert set(rec) == {"task", "ticket_id", "note", "payload", "output", "prompt_tokens", "completion_tokens", "latency_ms"}, f.name
        assert rec["task"] in ("classify_ticket", "draft_reply") and isinstance(json.loads(rec["output"]), dict)
        assert "fetched_at" not in json.dumps(rec["payload"]) and "Status" not in json.dumps(rec["payload"])
    assert "written for this course" in (ROOT / "recordings" / "README.md").read_text()


def test_three_recordings_are_wrong_on_purpose_and_say_so():
    notes = [json.loads(f.read_text())["note"] for f in RECORDINGS.glob("*.json")]
    assert sum(n.startswith("Wrong on purpose") for n in notes) == 4  # two tickets, a classification and a draft file each


def test_no_model_name_appears_in_the_app_the_endpoint_or_the_recordings():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    for base in (M10 / "start" / "app", M10 / "solution" / "app", ROOT / "mocks" / "model", ROOT / "recordings", M10 / "start" / "work", M10 / "solution" / "work"):
        for p in base.rglob("*"):
            if p.is_file() and p.suffix in (".py", ".json", ".md", ".html", ".sql", ".example"):
                text = p.read_text().lower()
                assert not any(n in text for n in names), p


def test_only_the_adapter_calls_a_model_endpoint():
    for tree in ("start", "solution"):
        for p in (M10 / tree / "app").rglob("*.py"):
            if "tests" not in p.parts and p.name != "adapter.py":
                assert "chat/completions" not in p.read_text(), p


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_only_the_identity_file_reads_the_lab_headers(tree):
    for p in (M10 / tree / "app").rglob("*.py"):
        if "tests" not in p.parts and p.name != "identity.py":
            assert "X-Lab-User" not in p.read_text() and "X-Lab-Tenant" not in p.read_text(), p


def test_the_message_that_opens_the_lab_names_the_three_conditions_and_the_switch():
    text = (ROOT / "packs" / "support" / "messages" / "assist-request.md").read_text()
    for part in ("on the page", "policy", "temporary password", "nothing to answer from", "turn the drafting off", "synthetic"):
        assert part in text
