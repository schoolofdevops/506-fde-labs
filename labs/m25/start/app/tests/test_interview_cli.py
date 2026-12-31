"""Module 25, test first: the command lines `python -m app.interview` and `python -m app.exercise`. No service: they read your working folder and write a few files.

Each test works in its own temp folder as the current folder, the way you run the commands from labs/fde-lab/.
"""
import contextlib
import io
import json
import os
from pathlib import Path

from app.exercise.__main__ import main as exercise_main
from app.interview.__main__ import main
from app.practical import data
from app.tests.test_interview_design import GOOD as DESIGN, make_root
from app.tests.test_interview_explain import GOOD as EXPLANATION, VAGUE as VAGUE_EXPLANATION
from app.tests.test_interview_plan import GOOD as PLAN, VAGUE as VAGUE_PLAN
from app.tests.test_interview_roleplay import LOG, READBACK


def run(*argv, cwd, entry=main):
    out, err = io.StringIO(), io.StringIO()
    before = os.getcwd()
    pack = data.PACK
    data.PACK = Path(before) / pack   # without FDE_LAB_ROOT the pack path is relative to the folder the tests started in; the pack does not move with the temp folder
    os.chdir(cwd)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = entry(list(argv))
            except SystemExit as e:
                code = e.code
    finally:
        os.chdir(before)
        data.PACK = pack
    return code, out.getvalue(), err.getvalue()


def put(cwd, name, text):
    f = cwd / "deliverables" / "purchasing" / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")


def last(out):
    return out.strip().splitlines()[-1]


# --- the clock -------------------------------------------------------------------------------------------

def test_timer_start_writes_the_record_and_says_what_stops_it(tmp_path):
    code, out, _ = run("timer", "start", cwd=tmp_path)
    assert code == 0 and last(out) == "PASS interview-timer: started"
    assert "timer stop" in out and set(json.loads((tmp_path / "var" / "interview-timer.json").read_text())) == {"start"}


def test_timer_stop_prints_the_time_and_says_no_check_reads_it(tmp_path):
    run("timer", "start", cwd=tmp_path)
    code, out, _ = run("timer", "stop", cwd=tmp_path)
    assert code == 0 and last(out).startswith("PASS interview-timer: stopped after 0:0")
    assert "Elapsed 0:0" in out and "within the practice target of 15:00" in out and "not a condition of any check" in out
    assert set(json.loads((tmp_path / "var" / "interview-timer.json").read_text())) == {"start", "stop"}


def test_timer_stop_with_no_start_is_exit_2_and_says_what_to_run(tmp_path):
    code, out, err = run("timer", "stop", cwd=tmp_path)
    assert code == 2 and "start the clock first" in err and out == ""


def test_timer_show_says_where_the_clock_stands(tmp_path):
    assert run("timer", "show", cwd=tmp_path)[0] == 2
    run("timer", "start", cwd=tmp_path)
    code, out, _ = run("timer", "show", cwd=tmp_path)
    assert code == 0 and "started" in out and "not stopped yet" in out
    run("timer", "stop", cwd=tmp_path)
    assert "Elapsed 0:0" in run("timer", "show", cwd=tmp_path)[1]


def test_a_long_run_is_still_a_pass(tmp_path):
    f = tmp_path / "var" / "interview-timer.json"
    f.parent.mkdir()
    f.write_text(json.dumps({"start": "2026-12-14T09:00:00Z"}), encoding="utf-8")
    code, out, _ = run("timer", "stop", cwd=tmp_path)
    assert code == 0 and "over the practice target of 15:00" in out and last(out).startswith("PASS interview-timer: stopped after ")


# --- the two written pieces ------------------------------------------------------------------------------

def test_explain_without_the_file_is_exit_2_and_says_how_to_make_it(tmp_path):
    code, out, err = run("explain", cwd=tmp_path)
    assert code == 2 and "uv run fde doc new test-explanation purchasing" in err


def test_explain_refuses_the_vague_draft_with_all_five_reasons(tmp_path):
    put(tmp_path, "test-explanation.md", VAGUE_EXPLANATION)
    code, out, _ = run("explain", cwd=tmp_path)
    assert code == 1 and last(out) == "FAIL interview-explain: 5 of 5 rules not met"
    assert out.splitlines()[0].split() == ["rule", "result", "why"] and out.count("not met") == 6


def test_explain_passes_the_reference_explanation(tmp_path):
    put(tmp_path, "test-explanation.md", EXPLANATION)
    code, out, _ = run("explain", cwd=tmp_path)
    assert code == 0 and last(out) == "PASS interview-explain: 5 of 5 rules met"


def test_plan_refuses_the_vague_draft_and_passes_the_reference_plan(tmp_path):
    put(tmp_path, "plan-30-60-90.md", VAGUE_PLAN)
    code, out, _ = run("plan", cwd=tmp_path)
    assert code == 1 and last(out) == "FAIL interview-plan: 2 of 5 rules not met"
    put(tmp_path, "plan-30-60-90.md", PLAN)
    code, out, _ = run("plan", cwd=tmp_path)
    assert code == 0 and last(out) == "PASS interview-plan: 5 of 5 rules met"


def test_plan_without_the_file_is_exit_2(tmp_path):
    code, _, err = run("plan", cwd=tmp_path)
    assert code == 2 and "uv run fde doc new plan-30-60-90 purchasing" in err


# --- the optional sections ---------------------------------------------------------------------------------

def test_roleplay_needs_the_interview_log(tmp_path):
    code, _, err = run("roleplay", cwd=tmp_path)
    assert code == 2 and "uv run fde ask purchasing imran" in err


def test_roleplay_start_counts_the_questions_already_in_the_log_and_the_check_ignores_them(tmp_path):
    put(tmp_path, "interview-log.md", LOG)
    put(tmp_path, "discovery-readback.md", READBACK)
    code, out, _ = run("roleplay", "start", cwd=tmp_path)
    assert code == 0 and "5 earlier questions are not counted" in out and last(out) == "PASS interview-roleplay: started"
    code, out, _ = run("roleplay", cwd=tmp_path)
    assert code == 1 and "0 of 5 different questions" in out and last(out).startswith("FAIL interview-roleplay: ")


def test_roleplay_without_a_start_counts_the_whole_log(tmp_path):
    put(tmp_path, "interview-log.md", LOG)
    put(tmp_path, "discovery-readback.md", READBACK)
    code, out, _ = run("roleplay", cwd=tmp_path)
    assert code == 0 and last(out) == "PASS interview-roleplay: 5 of 5 rules met"


def test_roleplay_with_no_readback_yet_still_counts_the_questions_and_says_what_is_missing(tmp_path):
    put(tmp_path, "interview-log.md", LOG)
    code, out, _ = run("roleplay", cwd=tmp_path)
    assert code == 1 and "discovery-readback.md is not there yet" in out and "5 of 5 different questions" in out


def test_design_refuses_a_bare_template_and_passes_the_reference_answers(tmp_path):
    put(tmp_path, "design-review.md", "# Review\n\n## When the ERP changes an answer\n<!-- x -->\n")
    code, out, _ = run("design", cwd=tmp_path)
    assert code == 1 and last(out) == "FAIL interview-design: 4 of 4 rules not met"
    make_root(tmp_path)
    put(tmp_path, "design-review.md", DESIGN)
    code, out, _ = run("design", cwd=tmp_path)
    assert code == 0 and last(out) == "PASS interview-design: 4 of 4 rules met"


def test_a_bad_command_is_exit_2(tmp_path):
    code, _, err = run("nonsense", cwd=tmp_path)
    assert code == 2 and "SKIP interview" in err


# --- the exercise ------------------------------------------------------------------------------------------

def test_exercise_answer_prints_the_answer_as_json_in_either_version(tmp_path):
    code, out, _ = run("answer", cwd=tmp_path, entry=exercise_main)
    new = json.loads(out)
    assert code == 0 and new["api_version"] == 2 and new["orders"][0]["expedited"] == "N" and len(new["orders"]) == 35
    code, out, _ = run("answer", "--old", cwd=tmp_path, entry=exercise_main)
    old = json.loads(out)
    assert code == 0 and old["api_version"] == 1 and old["orders"][0]["expedited"] is False


def test_exercise_report_reads_both_versions_and_says_whether_they_agree(tmp_path):
    code, out, _ = run("report", cwd=tmp_path, entry=exercise_main)
    assert "version 1 of the answer: 30 orders read, 4 expedited: PO-20107 PO-20114 PO-20121 PO-20128" in out
    assert (code == 0) == (last(out).startswith("PASS exercise-report")) and (code == 1) == (last(out).startswith("FAIL exercise-report"))
