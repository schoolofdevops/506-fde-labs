"""The release gate (module 15): the fingerprint of the code, the package, and how the checks add up to one verdict.

Nothing here needs the database, the page or the model endpoint: the parts that do are tested by the lab's own check.
"""
import tarfile

from app.release import fingerprint, gate


def tree(tmp_path, extra=None):
    (tmp_path / "app" / "__pycache__").mkdir(parents=True)
    (tmp_path / "app" / "main.py").write_text("print('page')\n")
    (tmp_path / "app" / "sub").mkdir()
    (tmp_path / "app" / "sub" / "rules.py").write_text("X = 1\n")
    (tmp_path / "app" / "__pycache__" / "main.cpython-312.pyc").write_bytes(b"cache")
    (tmp_path / "app" / ".env").write_text("TICKETING_API_TOKEN=lab\n")
    (tmp_path / "evals" / "dev" / "v1").mkdir(parents=True)
    (tmp_path / "evals" / "dev" / "v1" / "cases.jsonl").write_text('{"case_id": "c-001"}\n')
    for name, text in (extra or {}).items():
        (tmp_path / name).write_text(text)
    return tmp_path


# --- the fingerprint -------------------------------------------------------------------------------------------

def test_the_fingerprint_is_the_same_for_the_same_files(tmp_path):
    a, b = tree(tmp_path / "one"), tree(tmp_path / "two")
    assert fingerprint.tree_hash(a) == fingerprint.tree_hash(b)
    assert len(fingerprint.tree_hash(a)) == 64


def test_the_fingerprint_changes_when_a_code_file_or_a_labelled_case_changes(tmp_path):
    root = tree(tmp_path)
    before = fingerprint.tree_hash(root)
    (root / "app" / "sub" / "rules.py").write_text("X = 2\n")
    code = fingerprint.tree_hash(root)
    (root / "evals" / "dev" / "v1" / "cases.jsonl").write_text('{"case_id": "c-002"}\n')
    assert len({before, code, fingerprint.tree_hash(root)}) == 3


def test_the_fingerprint_ignores_caches_and_the_local_settings_file(tmp_path):
    root = tree(tmp_path)
    before = fingerprint.tree_hash(root)
    (root / "app" / "__pycache__" / "other.pyc").write_bytes(b"more cache")
    (root / "app" / ".pytest_cache").mkdir()
    (root / "app" / ".pytest_cache" / "v").write_text("x")
    (root / "app" / ".env").write_text("TICKETING_API_TOKEN=changed\n")
    assert fingerprint.tree_hash(root) == before


def test_the_fingerprint_changes_when_a_file_is_renamed(tmp_path):
    root = tree(tmp_path)
    before = fingerprint.tree_hash(root)
    (root / "app" / "sub" / "rules.py").rename(root / "app" / "sub" / "other.py")
    assert fingerprint.tree_hash(root) != before


# --- the package -----------------------------------------------------------------------------------------------

def test_the_package_holds_the_files_the_fingerprint_covers_and_nothing_else(tmp_path):
    root = tree(tmp_path)
    pkg = fingerprint.package(root, tmp_path / "out")
    names = sorted(fingerprint.listing(pkg.path))
    assert names == ["app/main.py", "app/sub/rules.py", "evals/dev/v1/cases.jsonl"]
    assert pkg.files == 3 and pkg.fingerprint == fingerprint.tree_hash(root)
    assert pkg.path.name == f"app-{pkg.fingerprint[:12]}.tar.gz" and tarfile.is_tarfile(pkg.path)


# --- how the checks add up -------------------------------------------------------------------------------------

def r(status, name="x"):
    return gate.Result(name, status, "detail")


def test_the_verdict_is_pass_only_when_every_check_passed():
    assert gate.verdict([r("pass"), r("pass")]) == 0


def test_the_verdict_is_fail_when_any_check_failed_even_if_another_could_not_run():
    assert gate.verdict([r("pass"), r("fail"), r("skip")]) == 1


def test_the_verdict_is_cannot_tell_when_a_check_could_not_run_and_none_failed():
    assert gate.verdict([r("pass"), r("skip")]) == 2


def test_a_line_names_the_check_and_what_it_found():
    assert gate.line(gate.Result("tests", "fail", "6 failed, 270 passed")) == "FAIL tests: 6 failed, 270 passed"
    assert gate.line(gate.Result("controls", "skip", "the page is not running")) == "SKIP controls: the page is not running"


def test_the_summary_of_a_test_run_is_its_last_line():
    assert gate.last_line("....\n\n=== 6 failed, 270 passed in 40.2s ===\n") == "=== 6 failed, 270 passed in 40.2s ==="
    assert gate.last_line("") == "no output"


def test_the_evaluation_passes_when_every_regression_case_passes_and_the_new_version_fails_no_dev_case():
    assert gate.evaluation_problem(["pass", "pass"], ["pass", "abstain", "pass"]) is None


def test_the_evaluation_fails_on_a_regression_case_that_does_not_pass():
    assert "1 of 2 regression cases" in gate.evaluation_problem(["pass", "fail"], ["pass"])


def test_the_evaluation_fails_on_a_dev_case_the_new_version_gets_wrong_but_not_on_an_abstain():
    assert "1 dev case" in gate.evaluation_problem(["pass"], ["pass", "fail"])
    assert gate.evaluation_problem(["pass"], ["abstain", "abstain"]) is None
