"""Customer pack two (support): the interview cards, the transcript and the three tickets hold together."""
import json
import re
import shutil

import pytest

from conftest import REAL_ROOT

PACK = REAL_ROOT / "packs" / "support"
PEOPLE = ["anjali", "tomas", "kenji", "farah", "dmitri"]
KEY_FACTS = {
    "anjali": ["real_deadline", "no_baseline"],
    "tomas": ["copy_time"],
    "kenji": ["sandbox_only"],
    "farah": ["restricted"],
    "dmitri": ["other_customer"],
}


@pytest.fixture
def sup(tmp_path, monkeypatch):
    shutil.copytree(PACK, tmp_path / "packs" / "support")
    monkeypatch.setenv("FDE_LAB_ROOT", str(tmp_path))
    monkeypatch.setenv("FDE_NOW", "2026-01-02T03:04:05Z")
    return tmp_path


def card(person):
    return json.loads((PACK / "people" / f"{person}.json").read_text(encoding="utf-8"))


def test_pack_is_synthetic_and_has_every_person():
    assert json.loads((PACK / "pack.json").read_text())["synthetic"] is True
    for p in PEOPLE:
        assert card(p)["person"] == p


@pytest.mark.parametrize("person,ids", KEY_FACTS.items())
def test_each_key_fact_exists(person, ids):
    have = {f["id"] for f in card(person)["facts"]}
    assert set(ids) <= have


def test_at_least_one_key_fact_needs_a_follow_up():
    facts = [f for p in PEOPLE for f in card(p)["facts"]]
    assert any(f.get("after") for f in facts if f["id"] in {i for v in KEY_FACTS.values() for i in v})


def test_every_answer_is_in_the_fallback_transcript():
    text = (PACK / "transcripts" / "first-meeting.md").read_text(encoding="utf-8")
    for p in PEOPLE:
        for f in card(p)["facts"]:
            assert f["answer"] in text, f"{p}/{f['id']} is missing from the transcript"


@pytest.fixture
def run_support(sup, capsys):
    from fieldkit.cli import main

    def _run(*argv):
        code = main(list(argv))
        out = capsys.readouterr()
        return code, out.out, out.err

    return _run


def test_a_vague_question_gets_a_polite_non_answer(run_support):
    for p in PEOPLE:
        code, out, _ = run_support("ask", "support", p, "What are the main problems with support?")
        assert code == 0
        assert out.startswith(card(p)["name"] + ": ")


def facts_in_log(sup):
    log = (sup / "deliverables" / "support" / "interview-log.md").read_text(encoding="utf-8")
    ids = set()
    for m in re.finditer(r"<!-- facts: ([^>]*?) -->", log):
        ids.update(x.strip() for x in m.group(1).split(",") if x.strip())
    return ids


def test_vague_questions_reveal_no_fact(sup, run_support):
    for p in PEOPLE:
        run_support("ask", "support", p, "What are the main problems with support?")
        run_support("ask", "support", p, "Tell me about the AI agent idea")
    assert facts_in_log(sup) == set()


def test_copy_time_needs_the_systems_question_first(sup, run_support):
    q = "How many minutes do you spend copying evidence for one ticket?"
    run_support("ask", "support", "tomas", q)
    assert "copy_time" not in facts_in_log(sup)
    run_support("ask", "support", "tomas", "Which systems do you open for one ticket?")
    run_support("ask", "support", "tomas", q)
    assert "copy_time" in facts_in_log(sup)


def test_the_concrete_questions_of_the_lab_reveal_the_key_facts(sup, run_support):
    asks = [
        ("anjali", "What does the CEO want exactly?"),
        ("anjali", "Where does the 50 percent figure come from?"),
        ("anjali", "Why Friday? Is there a deadline behind it?"),
        ("kenji", "What can you give us access to this week?"),
        ("farah", "Are some runbooks or customer records restricted?"),
        ("dmitri", "Does any other customer want something similar?"),
    ]
    for p, q in asks:
        run_support("ask", "support", p, q)
    got = facts_in_log(sup)
    for ids in KEY_FACTS.values():
        for i in ids:
            if i != "copy_time":
                assert i in got, i


def test_three_tickets_follow_the_id_pattern_and_copying_beats_writing():
    data = json.loads((PACK / "fixtures" / "last-three-tickets.json").read_text())
    tickets = data["tickets"]
    assert len(tickets) == 3
    for t in tickets:
        assert re.fullmatch(r"TKT-\d{5}", t["id"])
        copy = sum(e["minutes"] for e in t["events"] if e["kind"] == "lookup")
        write = sum(e["minutes"] for e in t["events"] if e["kind"] == "reply")
        assert copy > write
        assert t["events"][0]["kind"] == "intake" and t["events"][-1]["kind"] == "close"


@pytest.mark.parametrize("kind,fields", [
    ("stakeholder-map", ["Decision maker", "Champion", "Operator", "Blocker", "Support owner"]),
    ("discovery-notes", ["Observed facts", "Assumptions", "Three real examples", "Open questions"]),
])
def test_document_kinds_have_the_contract_fields(kind, fields):
    spec = json.loads((PACK / "docs" / f"{kind}.spec.json").read_text())
    assert [f["label"] for f in spec["fields"]] == fields
