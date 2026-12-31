"""Module 12: the check script, the restore points, the cases and the starting gaps. Offline, nothing started."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
M12 = ROOT.parent / "m12"
M11 = ROOT.parent / "m11"


def probe(code: str, package_root: Path):
    """Run a few lines against one tree's `app` package and return what they print as JSON."""
    full = (f"import sys, json; sys.path.insert(0, {str(package_root)!r}); sys.path.insert(1, {str(ROOT)!r}); sys.dont_write_bytecode = True\n" + code)
    p = subprocess.run([sys.executable, "-c", full], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def run_check(*args, ports="ticketing=1,postgres=1,app=1,model=1"):
    env = {"HOME": str(Path.home()), "PATH": os.environ["PATH"], "FDE_PORT_OVERRIDES": ports}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_m12.py"), *args], capture_output=True, text=True, env=env, cwd=ROOT)


def lines(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def test_check_with_nothing_running_is_exit_2_and_says_what_to_start():
    p = run_check("core")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 2 and last.startswith("SKIP m12-evals:") and "make m12-mocks" in last and "make db-up" in last


def test_check_with_bad_arguments_is_exit_2():
    p = run_check("nonsense")
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1].startswith("SKIP m12-evals")


def test_the_start_and_solution_apps_differ_only_in_the_two_files_the_learner_writes():
    differing = set()
    for a, b in ((M12 / "start" / "app", M12 / "solution" / "app"), (M12 / "solution" / "app", M12 / "start" / "app")):
        for p in a.rglob("*"):
            q = b / p.relative_to(a)
            if p.is_file() and "__pycache__" not in p.parts and (not q.is_file() or p.read_bytes() != q.read_bytes()):
                differing.add(p.relative_to(a).as_posix())
    assert sorted(differing) == ["evals/grade.py", "evals/report.py"]


def test_both_apps_keep_every_file_of_the_module_11_reference_unchanged():
    base = M11 / "solution" / "app"
    for tree in ("start", "solution"):
        for p in base.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                q = M12 / tree / "app" / p.relative_to(base)
                assert q.is_file() and q.read_bytes() == p.read_bytes(), (tree, p.relative_to(base))


def test_the_starting_code_stops_where_the_lab_says_and_the_reference_runs():
    code = ("from app.evals import grade, report\n"
            "from app.evals.cases import Case\n"
            "from app.evals.systems import Outcome\n"
            "case = Case('c-001', 'data_export', 'common', 'TKT-48213', ('ev-documents-1',), ('offer_draft',), 'draft')\n"
            "out = Outcome('draft', ('ev-documents-1',), ('ev-documents-1',), 2, 900, 700)\n"
            "res = {}\n"
            "for name, call in (('grade', lambda: grade.grade(case, out).result), ('percentile', lambda: report.percentile([1, 2, 3], 50)),\n"
            "                   ('cost', lambda: report.cost_per_accepted_task([report.Scored(case, out, grade.Verdict('pass', 'x'))]))):\n"
            "    try:\n        res[name] = call()\n    except NotImplementedError:\n        res[name] = 'not written'\n"
            "print(json.dumps(res))")
    assert probe(code, M12 / "start") == {"grade": "not written", "percentile": "not written", "cost": "not written"}
    assert probe(code, M12 / "solution") == {"grade": "pass", "percentile": 2, "cost": 700}


def test_the_work_files_start_with_four_cases_and_the_reference_adds_the_rest():
    start = lines(M12 / "start" / "work" / "dev" / "v1" / "cases.jsonl")
    ref = lines(M12 / "solution" / "work" / "dev" / "v1" / "cases.jsonl")
    assert [c["case_id"] for c in start] == ["c-001", "c-002", "c-003", "c-004"] and ref[:4] == start and len(ref) == 7
    names = lambda tree: sorted(p.relative_to(M12 / tree / "work").as_posix() for p in (M12 / tree / "work").rglob("*") if p.is_file())  # noqa: E731
    assert names("start") == ["README.md", "dev/v1/cases.jsonl"]
    assert names("solution") == ["README.md", "dev/v1/cases.jsonl", "regression/v1/cases.jsonl", "test/v1/cases.jsonl"]


def test_every_case_parses_has_its_tickets_real_category_and_a_stratum_in_every_set():
    from_seed = {}
    code = "from mocks.ticketing import seed\nprint(json.dumps({t['id']: t['category'] for t in seed.tickets()}))"
    from_seed = probe(code, M12 / "solution")
    parse = ("from app.evals import cases\nfrom pathlib import Path\n"
             "print(json.dumps([[c.case_id, c.ticket_id, c.category, c.stratum] for c in cases.load(Path(sys.argv[1]))]))")
    for rel in ("dev/v1", "regression/v1", "test/v1"):
        path = M12 / "solution" / "work" / rel / "cases.jsonl"
        p = subprocess.run([sys.executable, "-c", f"import sys, json; sys.path.insert(0, {str(M12 / 'solution')!r}); sys.path.insert(1, {str(ROOT)!r}); sys.dont_write_bytecode = True\n" + parse, str(path)],
                           capture_output=True, text=True)
        assert p.returncode == 0, p.stderr
        for case_id, ticket, category, stratum in json.loads(p.stdout):
            assert from_seed[ticket] == category, (rel, case_id, ticket)
    strata = {c["stratum"] for c in lines(M12 / "solution" / "work" / "dev" / "v1" / "cases.jsonl")}
    assert strata == {"common", "rare", "consequential"}


def test_the_held_out_cases_use_tickets_the_dev_set_does_not():
    dev = {c["ticket_id"] for c in lines(M12 / "solution" / "work" / "dev" / "v1" / "cases.jsonl")}
    held = {c["ticket_id"] for c in lines(M12 / "solution" / "work" / "test" / "v1" / "cases.jsonl")}
    assert held and not (dev & held)
    assert not (M12 / "start" / "work" / "test").exists()


def test_the_regression_cases_are_the_two_failures_copied_from_dev_with_a_reason():
    dev = {c["case_id"]: c for c in lines(M12 / "solution" / "work" / "dev" / "v1" / "cases.jsonl")}
    reg = lines(M12 / "solution" / "work" / "regression" / "v1" / "cases.jsonl")
    assert sorted(r["ticket_id"] for r in reg) == ["TKT-44026", "TKT-48590"]
    for r in reg:
        src = dev[r["from_case"]]
        assert src["ticket_id"] == r["ticket_id"] and r["why"].strip()
        assert {k: v for k, v in src.items() if k != "case_id"} == {k: v for k, v in r.items() if k not in ("case_id", "from_case", "why")}


def test_the_expected_evidence_of_every_recorded_draft_case_is_on_the_page_the_model_was_given():
    seen = {}
    for f in (ROOT / "recordings" / "m10").glob("*classify_ticket*.json"):
        rec = json.loads(f.read_text())
        seen.setdefault(rec["ticket_id"], set()).update(e["id"] for e in rec["payload"]["evidence"])
    for rel in ("dev/v1", "test/v1"):
        for c in lines(M12 / "solution" / "work" / rel / "cases.jsonl"):
            if c["ticket_id"] in seen:
                assert set(c["expected_evidence"]) <= seen[c["ticket_id"]], (rel, c["case_id"])


def test_the_optional_files_differ_from_the_dev_set_exactly_where_the_lab_says():
    dev = {c["case_id"]: c for c in lines(M12 / "solution" / "work" / "dev" / "v1" / "cases.jsonl")}
    for name, ids in (("reviewer-v1.jsonl", {"c-003", "c-007"}), ("dev-v2.jsonl", {"c-007"})):
        other = {c["case_id"]: c for c in lines(M12 / "optional" / name)}
        assert set(other) == set(dev)
        assert {i for i in dev if dev[i] != other[i]} == ids, name


def test_no_model_name_appears_in_the_module_12_files():
    names = ("gpt", "claude", "gemini", "llama", "qwen", "mistral")
    for base in (M12 / "start", M12 / "solution", M12 / "optional", ROOT / "packs" / "support" / "messages" / "eval-request.md"):
        for p in ([base] if base.is_file() else base.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".json", ".jsonl", ".md", ".html", ".sql", ".example", ".sh"):
                assert not any(n in p.read_text().lower() for n in names), p


def test_the_message_that_opens_the_lab_asks_for_the_three_things():
    text = (ROOT / "packs" / "support" / "messages" / "eval-request.md").read_text()
    for part in ("rare", "money or trust", "same cases", "counts, not adjectives", "test that fails", "release, hold", "sandbox", "synthetic"):
        assert part in text


def test_the_release_recommendation_kind_has_the_fields_the_contract_names():
    spec = json.loads((ROOT / "packs" / "support" / "docs" / "release-recommendation.spec.json").read_text())
    labels = [f["label"] for f in spec["fields"]]
    for need in ("Improvement", "Regression", "Abstain reason", "Counts by category", "Latency", "Cost per accepted task"):
        assert need in labels


@pytest.mark.parametrize("target", ["restore-m12:", "restore-m12-solution:", "m12-mocks:", "m12-migrate:", "m12-test:", "m12-check:", "m12-holdout:", "m12-reviewer:"])
def test_the_makefile_has_the_target(target):
    assert any(l.startswith(target) for l in (ROOT / "Makefile").read_text().splitlines())


def test_a_filled_release_recommendation_passes_the_document_check():
    """The title 'Release recommendation' contains the label 'Recommendation'; the check must read the section, not the title."""
    sys.path.insert(0, str(ROOT))
    from fieldkit.docs import build_template, check_text

    spec = json.loads((ROOT / "packs" / "support" / "docs" / "release-recommendation.spec.json").read_text())
    text = build_template(spec)
    import re
    for f in spec["fields"]:
        body = "release with a condition\n\nRun the gate before every release." if f.get("choices") else f"An answer for {f['label']}."
        text = re.sub(rf"(## {re.escape(f['label'])}\n)<!--.*?-->\n", lambda m: m.group(1) + body + "\n", text, flags=re.S)
    assert check_text(spec, text).ok
    bad = text.replace("release with a condition\n\nRun", "ship it\n\nRun")
    assert not check_text(spec, bad).ok
