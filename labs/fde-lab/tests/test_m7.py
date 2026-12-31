"""Module 7: the trace helper, the document kinds, the check script and the restore points. All synthetic, offline."""
import importlib.util
import json
import os
import shutil
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import pytest
import uvicorn

from app.main import create_app
from app.settings import Settings
from fieldkit import docs
from mocks.ticketing.testing import free_port, running_mock

ROOT = Path(__file__).resolve().parent.parent
M7 = ROOT.parent / "m7"
TOKEN = "lab-sandbox-token-not-real"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


trace = _load("trace_ticket")
c7 = _load("check_m7")


@contextmanager
def running_app(settings):
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    deadline = time.time() + 10
    while not server.started:
        assert time.time() < deadline, "the app did not start"
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}", port
    finally:
        server.should_exit = True
        t.join(timeout=5)


@pytest.fixture
def stack(tmp_path):
    logs = {"app": tmp_path / "app.log", "ticketing": tmp_path / "ticketing.log"}
    with running_mock(log_file=logs["ticketing"]) as turl:
        s = Settings(ticketing_base_url=turl, ticketing_api_token=TOKEN, log_file=logs["app"], request_timeout=5.0)
        with running_app(s) as (aurl, aport):
            yield {"app_url": aurl, "app_port": aport, "ticketing_port": int(turl.rsplit(":", 1)[1]), "logs": logs}


# ---- the trace helper ----

def test_trace_shows_both_services_in_time_order(stack):
    code, text = trace.run("TKT-48213", "lab-trace-1", stack["app_url"], stack["logs"]["app"], stack["logs"]["ticketing"])
    assert code == 0
    body = [l for l in text.splitlines() if l.startswith("+")]
    assert len(body) == 4
    assert [l.split()[2] for l in body] == ["app", "ticketing", "app", "app"]
    offsets = [float(l.split()[0].lstrip("+")) for l in body]
    assert offsets == sorted(offsets) and offsets[0] == 0.0
    assert text.splitlines()[-1].startswith("PASS trace-ticket") and "2 services" in text.splitlines()[-1]


def test_trace_ignores_lines_with_another_id(stack):
    trace.run("TKT-48377", "other-1", stack["app_url"], stack["logs"]["app"], stack["logs"]["ticketing"])
    code, text = trace.run("TKT-48213", "mine-1", stack["app_url"], stack["logs"]["app"], stack["logs"]["ticketing"])
    assert code == 0 and "TKT-48377" not in text


def test_trace_fails_when_one_service_never_saw_the_id(stack):
    empty = stack["logs"]["ticketing"].parent / "empty.log"
    empty.write_text("")  # as if the other service never logged the id
    code, text = trace.run("TKT-48213", "lost-1", stack["app_url"], stack["logs"]["app"], empty, wait=0.3)
    assert code == 1 and text.splitlines()[-1].startswith("FAIL trace-ticket") and "ticketing" in text.splitlines()[-1]


def test_trace_skips_when_the_app_is_not_running(tmp_path):
    code, text = trace.run("TKT-48213", "x", "http://127.0.0.1:1", tmp_path / "a", tmp_path / "t")
    assert code == 2 and text.splitlines()[-1].startswith("SKIP trace-ticket")


def test_trace_skips_when_a_log_file_is_missing(stack):
    stack["logs"]["app"].unlink(missing_ok=True)
    code, text = trace.run("TKT-48213", "x", stack["app_url"], stack["logs"]["app"].parent / "nope.log", stack["logs"]["ticketing"], wait=0.3)
    assert code == 2 and "SKIP trace-ticket" in text


# ---- document kinds, in a scratch lab ----

@pytest.fixture
def scratch(tmp_path, monkeypatch):
    shutil.copytree(ROOT / "packs" / "support", tmp_path / "packs" / "support")
    (tmp_path / "deliverables" / "support").mkdir(parents=True)
    monkeypatch.setenv("FDE_LAB_ROOT", str(tmp_path))
    return tmp_path


def put(scratch, kind, source=None):
    shutil.copy(M7 / "solution" / f"{kind}.md" if source is None else source, scratch / "deliverables" / "support" / f"{kind}.md")


@pytest.mark.parametrize("kind", ["data-flow", "environment-record", "api-gaps", "credential-list"])
def test_a_new_document_is_rejected_until_it_is_filled_in_and_the_reference_passes(scratch, kind):
    docs.new_document("support", kind)
    assert not docs.check_document("support", kind).ok
    put(scratch, kind)
    assert docs.check_document("support", kind).ok


def test_environment_record_has_the_contract_fields():
    spec = json.loads((ROOT / "packs/support/docs/environment-record.spec.json").read_text())
    assert [f["label"].lower() for f in spec["fields"]] == ["system of record", "deployment owner", "credentials", "network dependencies", "trust boundaries"]


def test_the_opening_message_exists_and_is_labelled_synthetic():
    text = (ROOT / "packs/support/messages/inherited-app.md").read_text()
    assert text.startswith("From: Kenji") and "synthetic" in text


# ---- the content checks ----

def test_data_flow_needs_a_mermaid_fence_and_named_boundaries():
    good = (M7 / "solution" / "data-flow.md").read_text()
    assert c7.data_flow_problems(good) == []
    no_fence = good.replace("```mermaid", "```text")
    assert any("mermaid" in p for p in c7.data_flow_problems(no_fence))
    unnamed = good.replace('subgraph tix_b["Ticketing system (the customer\'s sandbox)"]', 'subgraph tix_b["Somewhere else"]')
    assert any("Ticketing system" in p for p in c7.data_flow_problems(unnamed))
    one = "\n".join(l for l in good.splitlines() if not l.startswith(("- Application host", "- Ticketing system")))
    assert any("two" in p for p in c7.data_flow_problems(one))


def test_environment_record_must_use_the_same_boundary_names_and_name_the_facts():
    flow = (M7 / "solution" / "data-flow.md").read_text()
    rec = (M7 / "solution" / "environment-record.md").read_text()
    assert c7.record_problems(rec, c7.boundary_names(flow)) == []
    other = rec.replace("- Application host", "- The server")
    assert any("Application host" in p for p in c7.record_problems(other, c7.boundary_names(flow)))
    no_token = rec.replace("TICKETING_API_TOKEN", "the token").replace("`the token`", "the token")
    assert any("TICKETING_API_TOKEN" in p for p in c7.record_problems(no_token, c7.boundary_names(flow)))


def test_gaps_check_needs_all_three_findings():
    good = (M7 / "solution" / "api-gaps.md").read_text()
    assert c7.gaps_problems(good) == []
    assert any("Page size" in p for p in c7.gaps_problems(good.replace("50", "fifty").replace("500", "many")))
    assert any("Field name" in p for p in c7.gaps_problems(good.replace("modified_at", "changed_at")))
    assert any("Error response" in p for p in c7.gaps_problems(good.replace("429", "an error")))


# The live app grows with every module (module 10 adds a model key), so these tests read the module 7 reference app.
M7_APP = M7 / "solution" / "app"


def test_credential_scan_finds_the_token_and_the_unused_database_url():
    found = c7.secret_names(M7_APP)
    assert found == {"TICKETING_API_TOKEN": True, "DATABASE_URL": False}


def test_credential_check_compares_with_what_the_code_does():
    good = (M7 / "solution" / "credential-list.md").read_text()
    assert c7.credential_problems(good, M7_APP) == []
    wrong = good.replace("| DATABASE_URL | no |", "| DATABASE_URL | yes |")
    assert any("DATABASE_URL" in p and "used" in p for p in c7.credential_problems(wrong, M7_APP))
    missing = "\n".join(l for l in good.splitlines() if "DATABASE_URL" not in l or "remove" in l)
    assert any("DATABASE_URL" in p for p in c7.credential_problems(missing, M7_APP))
    no_owner = good.replace("Kenji, IT administrator at Corvane Software, whose team issued the sandbox token", " ")
    assert any("owner" in p for p in c7.credential_problems(no_owner, M7_APP))


def test_readme_must_name_the_variable_the_code_reads():
    assert c7.readme_problems((M7 / "start" / "app" / "README.md").read_text())
    assert c7.readme_problems((M7 / "solution" / "app" / "README.md").read_text()) == []


# ---- the core check, end to end in a scratch lab ----

def run_check(stack, scratch, monkeypatch, capsys, argv=()):
    monkeypatch.setenv("FDE_PORT_OVERRIDES", f"app={stack['app_port']},ticketing={stack['ticketing_port']}")
    monkeypatch.setenv("M7_APP_LOG", str(stack["logs"]["app"]))
    monkeypatch.setenv("M7_TICKETING_LOG", str(stack["logs"]["ticketing"]))
    code = c7.main(list(argv))
    return code, capsys.readouterr().out


def test_core_check_passes_with_the_reference_work(stack, scratch, monkeypatch, capsys):
    for k in ("data-flow", "environment-record"):
        put(scratch, k)
    code, out = run_check(stack, scratch, monkeypatch, capsys, ["core", "--readme", str(M7 / "solution" / "app" / "README.md")])
    assert code == 0 and out.splitlines()[-1] == "PASS m7-environment", out


def test_core_check_fails_on_the_stale_readme_and_missing_documents(stack, scratch, monkeypatch, capsys):
    code, out = run_check(stack, scratch, monkeypatch, capsys, ["core", "--readme", str(M7 / "start" / "app" / "README.md")])
    assert code == 1 and out.splitlines()[-1].startswith("FAIL m7-environment: not yet right: ")
    assert "readme" in out.splitlines()[-1] and "data-flow" in out.splitlines()[-1]


def test_core_check_skips_when_the_app_is_not_running(scratch, monkeypatch, capsys):
    monkeypatch.setenv("FDE_PORT_OVERRIDES", "app=1,ticketing=1")
    code = c7.main(["core"])
    out = capsys.readouterr().out
    assert code == 2 and out.splitlines()[-1].startswith("SKIP m7-environment:")


def test_optional_checks_pass_with_the_reference_and_fail_without(scratch, monkeypatch, capsys):
    monkeypatch.setattr(c7, "secret_names", lambda _dir, scan=c7.secret_names: scan(M7_APP))
    code = c7.main(["gaps"])
    assert code == 2 and capsys.readouterr().out.startswith("SKIP m7-gaps")
    put(scratch, "api-gaps"); put(scratch, "credential-list")
    assert c7.main(["gaps"]) == 0 and capsys.readouterr().out.splitlines()[-1] == "PASS m7-gaps"
    assert c7.main(["credentials"]) == 0 and capsys.readouterr().out.splitlines()[-1] == "PASS m7-credentials"
    (scratch / "deliverables/support/api-gaps.md").write_text("# Gaps\n\n## Page size\n50\n\n## Field name\nx\n\n## Error response\ny\n")
    assert c7.main(["gaps"]) == 1 and capsys.readouterr().out.splitlines()[-1].startswith("FAIL m7-gaps: ")


# ---- the restore points ----

def tree(p):
    return {str(f.relative_to(p)): f.read_bytes() for f in sorted(p.rglob("*")) if f.is_file() and "__pycache__" not in f.parts}


def test_start_and_solution_apps_differ_only_in_readme_and_env():
    a, b = tree(M7 / "start" / "app"), tree(M7 / "solution" / "app")
    assert {k for k in set(a) | set(b) if a.get(k) != b.get(k)} == {"README.md", ".env"}
    assert ".env" not in a and b[".env"] == b[".env.example"]


def test_the_start_app_is_stale_in_exactly_the_documented_places():
    start = (M7 / "start" / "app" / "README.md").read_text()
    for stale in ("requirements.txt", "TICKETING_URL", "/ticket/", "LOG_DIR", "X-User"):
        assert stale in start
    good = (M7 / "solution" / "app" / "README.md").read_text()
    for stale in ("requirements.txt", "TICKETING_URL", "/ticket/", "LOG_DIR", "X-User "):
        assert stale not in good
    for fresh in ("TICKETING_BASE_URL", "/tickets/", "APP_LOG_FILE", "X-Lab-User", "X-Lab-Tenant", "var/app.log"):
        assert fresh in good
