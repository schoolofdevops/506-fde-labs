"""Module 24, test first: what the case study builder may take from your working folder, and what it never takes. Pure: names and a temp folder, no service.

The builder copies four named files from deliverables/purchasing/ and nothing else. A file whose name looks like a secret is refused by name; it is never opened.
"""
from app.casestudy import sources


def touch(base, name, text="x\n"):
    f = base / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")
    return f


def test_a_secret_is_known_by_its_name():
    for name in (".env", "app/.env", ".env.local", "deliverables/key.pem", "id_rsa", "deploy.key", "credentials.json", "terraform.tfstate", "id_ed25519.pub"):
        assert sources.is_secret_name(name), name
    for name in ("README.md", "decisions.md", ".env.example", "data/purchase_orders.csv", "evidence/erp-profile.toml", "reproduce.py"):
        assert not sources.is_secret_name(name), name


def test_the_plan_lists_the_four_files_and_says_which_are_there(tmp_path):
    d = tmp_path / "deliverables" / "purchasing"
    touch(d, "acceptance-test.md")
    touch(d, "plan-12h.md")
    touch(d, "profiles/erp.toml")
    plan = {s.path: s for s in sources.plan(tmp_path)}
    assert list(plan) == ["acceptance-test.md", "plan-12h.md", "profiles/erp.toml", "interview-log.md"]
    assert [plan[p].status for p in plan] == ["use", "use", "use", "not there"]
    assert plan["profiles/erp.toml"].target == "evidence/erp-profile.toml"
    assert plan["interview-log.md"].required is False


def test_a_required_file_that_is_missing_is_reported_by_name(tmp_path):
    d = tmp_path / "deliverables" / "purchasing"
    touch(d, "plan-12h.md")
    missing = [s.path for s in sources.missing_required(sources.plan(tmp_path))]
    assert missing == ["acceptance-test.md", "profiles/erp.toml"]


def test_the_optional_interview_log_may_be_missing(tmp_path):
    d = tmp_path / "deliverables" / "purchasing"
    for name in ("acceptance-test.md", "plan-12h.md", "profiles/erp.toml"):
        touch(d, name)
    assert sources.missing_required(sources.plan(tmp_path)) == []


def test_secret_looking_files_in_the_working_folder_are_found_by_name(tmp_path):
    touch(tmp_path, ".env", "TOKEN-FOR-THE-TEST\n")
    touch(tmp_path, "app/.env", "TOKEN-FOR-THE-TEST\n")
    touch(tmp_path, "app/.env.example", "NAME=\n")
    touch(tmp_path, "deliverables/purchasing/credentials.json", "{}\n")
    touch(tmp_path, "deliverables/purchasing/plan-12h.md")
    assert sources.refused_found(tmp_path) == [".env", "app/.env", "deliverables/purchasing/credentials.json"]


def test_nothing_refused_when_nothing_looks_like_a_secret(tmp_path):
    touch(tmp_path, "deliverables/purchasing/plan-12h.md")
    assert sources.refused_found(tmp_path) == []


def test_a_built_repository_is_searched_for_secret_names_and_git_is_skipped(tmp_path):
    touch(tmp_path, "README.md")
    touch(tmp_path, "data/x.csv")
    touch(tmp_path, ".git/config")
    touch(tmp_path, "evidence/.env")
    assert sources.secret_names_in(tmp_path) == ["evidence/.env"]
