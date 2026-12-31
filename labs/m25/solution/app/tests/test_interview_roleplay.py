"""Module 25, test first (optional section): the discovery role-play. Pure: the interview log in, results out.

You ask the buyer's card questions with `fde ask`. The log keeps every question, answer and the facts the answer revealed. Five rules read your role-play: how many
different questions, how many facts and whether the decision that hurts is among them, your readback, whether every figure in it came from an answer, and whether it
says what you still do not know.
"""
import os
import shutil
from pathlib import Path

from app.interview import roleplay, text

RULES = text.load()["roleplay"]
KIT = Path(os.environ.get("FDE_LAB_ROOT") or ".")

ANSWERS = {
    "day": "I open the ERP at seven, go through the low-stock list, and spend the rest of the morning on the phone with suppliers.",
    "decision": "The decision that costs us is the weekly reorder: which parts to order, how many, and whether to pay to rush one. Last quarter three assembly lines stopped.",
    "units": "The supplier sheet counts in cases, and the warehouse counts in pieces. A case of seals is twelve pieces, a case of bearings is twenty.",
    "budget": "I can commit up to 400,000 rupees a week without the director's signature. Above that I need it.",
    "data_rule": "Our supplier contracts say price lists do not leave our network.",
    "success": "I will call it working if fewer lines stop for lack of a part and I spend no more on rush orders.",
}


def entry(n, question, fact):
    return (f"\n## 2026-12-14T09:{n:02d}:00Z imran\n\n**Q:** {question}\n\n**A (Imran):** {ANSWERS[fact]}\n\n<!-- facts: {fact} -->\n")


LOG = "# Interview log: purchasing\n\nEvery question and answer is added here by `fde ask`. Do not edit earlier entries.\n" + "".join([
    entry(1, "What does a typical day look like?", "day"), entry(2, "Which decision hurts the most?", "decision"),
    entry(3, "How are quantities counted, in cases or pieces?", "units"), entry(4, "What is your spending limit?", "budget"),
    entry(5, "What would convince you it works?", "success")])

READBACK = """# Discovery readback

## The decision that hurts
The weekly reorder: which parts to order, how many, and whether to pay to rush one.

## What I found out
He works from the low-stock list each morning. The supplier sheet counts in cases and the warehouse counts in pieces, so someone does a sum in their head. He can commit up to 400,000 rupees a week alone.

## What I do not know yet
How often is the sum wrong? Who signs above his limit?
"""


def check(log=LOG, readback=READBACK, since=0):
    return roleplay.check(roleplay.entries(log)[since:], readback, RULES)


def failed_ids(results):
    return [r.id for r in results if not r.ok]


def test_the_log_is_read_into_question_answer_and_fact_ids():
    found = roleplay.entries(LOG)
    assert [e.person for e in found] == ["imran"] * 5
    assert found[1].question == "Which decision hurts the most?" and found[1].facts == ["decision"] and "weekly reorder" in found[1].answer
    assert [e.facts for e in found] == [["day"], ["decision"], ["units"], ["budget"], ["success"]]


def test_an_answer_that_revealed_nothing_has_no_fact_ids():
    log = LOG + "\n## 2026-12-14T09:09:00Z imran\n\n**Q:** How is the weather?\n\n**A (Imran):** I am not sure what you mean.\n\n<!-- facts:  -->\n"
    last = roleplay.entries(log)[-1]
    assert last.question == "How is the weather?" and last.facts == []


def test_the_log_that_fde_ask_writes_is_the_log_this_reads(tmp_path):
    from fieldkit import interview
    shutil.copytree(KIT / "packs" / "purchasing", tmp_path / "packs" / "purchasing")
    before = os.environ.get("FDE_LAB_ROOT")
    os.environ["FDE_LAB_ROOT"] = str(tmp_path)
    try:
        interview.ask("purchasing", "imran", "Which decision hurts the most?")
        interview.ask("purchasing", "imran", "How is the weather?")
        interview.ask("purchasing", "imran", "How are quantities counted, in cases or pieces?")
    finally:
        if before is None:
            del os.environ["FDE_LAB_ROOT"]
        else:
            os.environ["FDE_LAB_ROOT"] = before
    found = roleplay.entries((tmp_path / "deliverables" / "purchasing" / "interview-log.md").read_text(encoding="utf-8"))
    assert [(e.person, e.facts) for e in found] == [("imran", ["decision"]), ("imran", []), ("imran", ["units"])]


def test_the_five_rules_run_in_a_fixed_order_and_a_good_role_play_meets_all():
    results = check()
    assert [r.id for r in results] == ["questions", "found", "readback", "grounded", "open"]
    assert failed_ids(results) == [], [(r.id, r.why) for r in results]


def test_questions_counts_different_questions_only():
    same = "".join(entry(n, "Which decision hurts the most?", "decision") for n in range(1, 8))
    r = check("# log\n" + same)[0]
    assert not r.ok and "1 of 5" in r.why
    assert not check(LOG, since=1)[0].ok and "4 of 5" in check(LOG, since=1)[0].why


def test_found_needs_enough_facts_and_the_decision_that_hurts():
    log = "# log\n" + "".join([entry(1, "What does a typical day look like?", "day"), entry(2, "How are quantities counted, in cases or pieces?", "units"),
                               entry(3, "What is your spending limit?", "budget"), entry(4, "What would convince you it works?", "success"),
                               entry(5, "Can supplier prices go to an outside service?", "data_rule")])
    r = check(log)[1]
    assert not r.ok and "decision" in r.why and "5 facts" not in r.why
    r = check("# log\n" + entry(1, "What does a typical day look like?", "day") + entry(2, "Which decision hurts the most?", "decision"))[1]
    assert not r.ok and "2 of 4" in r.why


def test_readback_needs_its_three_parts_with_enough_words():
    r = check(readback=READBACK.replace("## What I found out", "## Notes"))[2]
    assert not r.ok and "What I found out (0 of 15 words)" in r.why
    r = check(readback=READBACK.replace("The weekly reorder: which parts to order, how many, and whether to pay to rush one.", "The reorder."))[2]
    assert not r.ok and "The decision that hurts (2 of 8 words)" in r.why


def test_grounded_refuses_a_figure_that_no_answer_gave():
    r = check(readback=READBACK.replace("400,000", "700,000"))[3]
    assert not r.ok and "700000" in r.why
    assert check(readback=READBACK.replace("400,000", "400000"))[3].ok


def test_grounded_reads_only_the_answers_of_this_role_play():
    r = check(since=4, readback=READBACK)[3]
    assert not r.ok and "400000" in r.why


def test_open_needs_a_question_under_what_i_do_not_know_yet():
    r = check(readback=READBACK.replace("How often is the sum wrong? Who signs above his limit?", "Nothing, I know it all."))[4]
    assert not r.ok
    assert check(readback=READBACK.replace("How often is the sum wrong? Who signs above his limit?", "Who signs above his limit?"))[4].ok


def test_the_marker_counts_the_entries_before_the_role_play(tmp_path):
    f = tmp_path / "var" / "roleplay.json"
    assert roleplay.since(f, roleplay.entries(LOG)) == roleplay.entries(LOG)
    roleplay.mark(f, 3)
    assert [e.facts for e in roleplay.since(f, roleplay.entries(LOG))] == [["budget"], ["success"]]
