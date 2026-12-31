"""Module 13: the check script, the restore points, the starting gap and the documents. Offline, nothing started."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M13 = ROOT.parent / "m13"
M12 = ROOT.parent / "m12"
CHANGED = {"settings.py", "main.py", "ai/__main__.py", "ai/adapter.py", "actions/__main__.py"}   # module 12 files module 13 edits
ADDED = {"ai/egress.py", "review/__init__.py", "review/__main__.py", "tests/test_egress.py", "tests/test_model_guard.py", "tests/test_review.py"}


def probe(code: str, package_root: Path):
    full = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.dont_write_bytecode = True\n" + code)
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m13.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def files(base: Path) -> dict[str, bytes]:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m13-architecture:") and "make m13-mocks" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m13-architecture")


def test_the_start_and_solution_apps_differ_only_in_the_two_files_the_learner_edits():
    a, b = files(M13 / "start" / "app"), files(M13 / "solution" / "app")
    assert set(a) == set(b)
    assert sorted(k for k in a if a[k] != b[k]) == ["ai/adapter.py", "ai/egress.py"]


@pytest.mark.parametrize("tree", ["start", "solution"])
def test_both_apps_keep_every_module_12_file_except_the_five_this_module_edits(tree):
    base, mine = files(M12 / "solution" / "app"), files(M13 / tree / "app")
    for name, data in base.items():
        assert name in mine, name
        if name not in CHANGED:
            assert mine[name] == data, (tree, name)
    assert ADDED <= set(mine) - set(base)
    assert set(mine) - set(base) == ADDED


def test_the_starting_code_stops_where_the_lab_says_and_the_reference_runs():
    code = ("import httpx\n"
            "from app.ai.egress import decide\nfrom app.ai.switches import Switches\nfrom app.ai.adapter import ModelClient\n"
            "res = {}\n"
            "try:\n    res['decide'] = decide(Switches(True, False), 'http://127.0.0.1:8613/v1', ('127.0.0.1',))\n"
            "except NotImplementedError:\n    res['decide'] = 'not written'\n"
            "class No:\n    def refusal(self, url): return 'blocked: test'\n"
            "seen = []\n"
            "def handler(req):\n    seen.append(1)\n    return httpx.Response(200, json={'model': 'm', 'choices': [{'message': {'content': '{}'}}], 'usage': {'total_tokens': 1}, 'lab': {'source': 'recording', 'latency_ms': 1}})\n"
            "c = ModelClient('http://127.0.0.1:8613/v1', 'k', 'm', 5.0, egress=No())\n"
            "c._http = httpx.Client(base_url='http://127.0.0.1:8613/v1', transport=httpx.MockTransport(handler))\n"
            "res['source'] = c.complete('classify_ticket', {}).source\nres['requests'] = len(seen)\n"
            "print(json.dumps(res))")
    assert probe(code, M13 / "start") == {"decide": "not written", "source": "recording", "requests": 1}
    got = probe(code, M13 / "solution")
    assert got["decide"].startswith("blocked: ") and got["source"] == "fallback" and got["requests"] == 0


def test_the_model_endpoint_counts_the_requests_that_reach_it():
    text = (ROOT / "mocks" / "model" / "app.py").read_text()
    assert '"/_lab/calls"' in text and 'state["completions"] += 1' in text


def test_no_model_name_appears_in_the_module_13_files():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    for base in (M13, ROOT / "packs" / "support" / "messages" / "late-restriction.md"):
        for p in ([base] if base.is_file() else base.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".json", ".jsonl", ".md", ".html", ".sql", ".example", ".sh"):
                assert not any(n in p.read_text().lower() for n in names), p


def test_the_message_that_opens_the_lab_asks_for_the_three_things():
    text = (ROOT / "packs" / "support" / "messages" / "late-restriction.md").read_text()
    for part in ("switched off", "nothing left", "Count what reaches", "one-page decision", "who is allowed in", "sandbox", "synthetic"):
        assert part in text


def test_the_adr_kind_has_the_fields_the_contract_names():
    spec = json.loads((ROOT / "packs" / "support" / "docs" / "adr.spec.json").read_text())
    assert [f["label"] for f in spec["fields"]] == ["Context", "Options", "Decision", "Consequences", "Fallback"]


@pytest.mark.parametrize("kind", ["adr", "review-answers", "deployment-comparison"])
def test_the_reference_document_passes_the_document_check_and_the_empty_template_does_not(kind):
    sys.path.insert(0, str(ROOT))
    from fieldkit.docs import build_template, check_text

    spec = json.loads((ROOT / "packs" / "support" / "docs" / f"{kind}.spec.json").read_text())
    assert check_text(spec, (M13 / "solution" / "work" / f"{kind}.md").read_text()).ok
    assert not check_text(spec, build_template(spec)).ok


def test_the_reference_decision_names_the_switch_and_says_what_comes_back():
    text = (M13 / "solution" / "work" / "adr.md").read_text()
    assert "EXTERNAL_MODEL_CALLS" in text.split("## Decision")[1].split("##")[0]
    assert "MODEL_ALLOWED_HOSTS" in text.split("## Fallback")[1]


@pytest.mark.parametrize("target", ["restore-m13:", "restore-m13-solution:", "m13-mocks:", "m13-migrate:", "m13-app:", "m13-test:", "m13-check:"])
def test_the_makefile_has_the_target(target):
    assert any(l.startswith(target) for l in (ROOT / "Makefile").read_text().splitlines())
