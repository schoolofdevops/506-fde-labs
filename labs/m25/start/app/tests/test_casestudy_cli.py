"""Module 24, test first: the command line of the case study builder. No service: it reads your working folder and the seed file, and writes one folder.

Each test works in its own temp folder as the current folder, the way you run the commands from labs/fde-lab/.
"""
import contextlib
import io
import os
from pathlib import Path

from app.casestudy.__main__ import main
from app.practical import data
from app.tests.test_casestudy_build import working_folder
from app.tests.test_casestudy_rules import DECISIONS, README
from app.tests.test_casestudy_story import DEMO, STORIES


def run(*argv, cwd):
    out, err = io.StringIO(), io.StringIO()
    before = os.getcwd()
    pack = data.PACK
    data.PACK = Path(before) / pack   # without FDE_LAB_ROOT the pack path is relative to the folder the tests started in; the pack does not move with the temp folder
    os.chdir(cwd)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(list(argv))
            except SystemExit as e:
                code = e.code
    finally:
        os.chdir(before)
        data.PACK = pack
    return code, out.getvalue(), err.getvalue()


def finished_repo(tmp_path):
    work = working_folder(tmp_path)
    assert run("build", cwd=work)[0] == 0
    (work / "case-study" / "README.md").write_text(README, encoding="utf-8")
    (work / "case-study" / "decisions.md").write_text(DECISIONS, encoding="utf-8")
    return work


def test_sources_lists_the_four_files_and_the_names_it_never_takes(tmp_path):
    work = working_folder(tmp_path)
    code, out, err = run("sources", cwd=work)
    assert code == 0 and err == ""
    assert "acceptance-test.md" in out and "evidence/erp-profile.toml" in out and "not there" in out
    assert "Never taken, by name: .env, .env.*" in out
    assert out.strip().splitlines()[-1] == "PASS casestudy-sources: 3 files to take, 1 optional not there, 0 refused"


def test_sources_lists_a_secret_by_name_and_never_prints_what_is_in_it(tmp_path):
    work = working_folder(tmp_path, with_secrets=True)
    code, out, err = run("sources", cwd=work)
    assert code == 0 and "SECRET-TOKEN" not in out + err
    assert "refused  .env" in out and "refused  app/.env" in out and "refused  deliverables/purchasing/credentials.json" in out
    assert out.strip().splitlines()[-1].endswith("5 refused")


def test_sources_says_what_is_missing_and_how_to_get_it_back(tmp_path):
    work = working_folder(tmp_path)
    (work / "deliverables" / "purchasing" / "acceptance-test.md").unlink()
    code, out, err = run("sources", cwd=work)
    assert code == 2 and err.startswith("SKIP casestudy: ") and "acceptance-test.md" in err and "make restore-m24" in err


def test_build_writes_the_repository_and_check_says_which_two_rules_wait_for_you(tmp_path):
    work = working_folder(tmp_path)
    code, out, err = run("build", cwd=work)
    assert code == 0 and err == ""
    assert out.strip().splitlines()[-1] == "PASS casestudy-build: 12 files written to case-study/"
    assert "reproduce.py" in out and "you write the reasons" in out and str(tmp_path) not in out
    code, out, err = run("check", cwd=work)
    assert code == 1
    lines = out.strip().splitlines()
    assert lines[0].split() == ["rule", "result", "why"]
    assert any(l.startswith("story") and "not met" in l for l in lines) and any(l.startswith("decisions") and "not met" in l for l in lines)
    assert lines[-1] == "FAIL casestudy-check: 2 of 8 rules not met"
    assert all(l == l.rstrip() for l in lines)


def test_build_will_not_overwrite_a_folder(tmp_path):
    work = working_folder(tmp_path)
    assert run("build", cwd=work)[0] == 0
    code, out, err = run("build", cwd=work)
    assert code == 2 and "already exists" in err and out == ""


def test_check_passes_a_finished_repository(tmp_path):
    work = finished_repo(tmp_path)
    code, out, err = run("check", cwd=work)
    assert code == 0, out
    assert out.strip().splitlines()[-1] == "PASS casestudy-check: 8 of 8 rules met"


def test_check_names_the_labelled_rule_when_a_result_is_not_labelled(tmp_path):
    work = finished_repo(tmp_path)
    f = work / "case-study" / "README.md"
    f.write_text(README.replace("## Limits", "Stockouts fell by 53% and rush orders by half.\n\n## Limits"), encoding="utf-8")
    code, out, err = run("check", cwd=work)
    assert code == 1 and "FAIL casestudy-check: 1 of 8 rules not met" in out
    assert [l for l in out.splitlines() if l.startswith("labelled")][0].split()[1] == "not"


def test_check_without_a_repository_says_how_to_make_one(tmp_path):
    work = working_folder(tmp_path)
    code, out, err = run("check", cwd=work)
    assert code == 2 and "case-study/ is not there" in err and "python -m app.casestudy build" in err


def test_demo_init_writes_the_template_once_and_the_template_fails_the_check(tmp_path):
    work = finished_repo(tmp_path)
    code, out, err = run("demo", "--init", cwd=work)
    assert code == 0 and out.strip() == "created case-study/demo.md (five parts to fill in, three minutes at most)"
    code, out, err = run("demo", "--init", cwd=work)
    assert code == 0 and out.strip().startswith("kept case-study/demo.md")
    code, out, err = run("demo", cwd=work)
    assert code == 1 and out.strip().splitlines()[-1].startswith("FAIL casestudy-demo: ")


def test_demo_passes_a_good_script_and_prints_the_time(tmp_path):
    work = finished_repo(tmp_path)
    (work / "case-study" / "demo.md").write_text(DEMO, encoding="utf-8")
    code, out, err = run("demo", cwd=work)
    assert code == 0, out
    assert out.strip().splitlines()[-1] == "PASS casestudy-demo: 5 of 5 rules met"
    assert "limit 3:00" in out


def test_stories_check_reads_the_decision_numbers_from_the_log(tmp_path):
    work = finished_repo(tmp_path)
    code, out, err = run("stories", "--init", cwd=work)
    assert code == 0 and out.strip().startswith("created case-study/stories.md")
    assert run("stories", cwd=work)[0] == 1
    (work / "case-study" / "stories.md").write_text(STORIES, encoding="utf-8")
    code, out, err = run("stories", cwd=work)
    assert code == 0, out
    assert out.strip().splitlines()[-1] == "PASS casestudy-stories: 8 of 8 rules met"
    (work / "case-study" / "stories.md").write_text(STORIES.replace("D1 and D3", "D9"), encoding="utf-8")
    code, out, err = run("stories", cwd=work)
    assert code == 1 and "no decision of decisions.md is named in: Customer-facing" in out


def test_an_unknown_command_is_exit_2_and_says_where_to_look(tmp_path):
    code, out, err = run("nonsense", cwd=tmp_path)
    assert code == 2 and err.startswith("SKIP casestudy: ") and "--help" in err
