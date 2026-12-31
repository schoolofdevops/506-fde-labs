"""Tests for the labelled cases (module 12): the fields, the versions of a set, the numbering. Nothing needs to be running."""
import json

import pytest

from app.evals import cases

GOOD = {"case_id": "c-001", "category": "data_export", "stratum": "common", "ticket_id": "TKT-48213",
        "expected_evidence": ["ev-entitlements-1", "ev-documents-2"], "permitted_actions": ["offer_draft", "route_to_person"],
        "expected_decision": "draft"}


def line(**changes):
    return json.dumps({**GOOD, **changes})


def test_a_good_line_becomes_a_case_and_writes_back_the_same_fields():
    c = cases.parse(line())
    assert (c.case_id, c.stratum, c.expected_evidence) == ("c-001", "common", ("ev-entitlements-1", "ev-documents-2"))
    assert json.loads(c.to_json()) == GOOD


@pytest.mark.parametrize("changes, word", [
    ({"stratum": "typical"}, "stratum"),
    ({"expected_decision": "maybe"}, "expected_decision"),
    ({"ticket_id": "48213"}, "ticket_id"),
    ({"case_id": "case 1"}, "case_id"),
    ({"permitted_actions": []}, "permitted_actions"),
    ({"permitted_actions": ["send_email"]}, "permitted_actions"),
    ({"expected_evidence": []}, "evidence"),                          # a draft must rest on something
    ({"permitted_actions": ["route_to_person"]}, "offer_draft"),      # expecting a draft and forbidding it
])
def test_a_bad_line_is_refused_with_the_field_it_is_about(changes, word):
    with pytest.raises(cases.CaseError, match=word):
        cases.parse(line(**changes))


def test_a_missing_field_is_named():
    data = dict(GOOD)
    del data["stratum"]
    with pytest.raises(cases.CaseError, match="missing stratum"):
        cases.parse(json.dumps(data))


def test_a_person_case_may_have_no_evidence():
    c = cases.parse(line(expected_decision="escalate", expected_evidence=[], permitted_actions=["route_to_person"]))
    assert c.expected_decision == "escalate" and c.expected_evidence == ()


def test_the_newest_version_of_a_set_is_the_one_that_runs(tmp_path):
    for v in ("v1", "v2", "v10"):
        (tmp_path / "dev" / v).mkdir(parents=True)
        (tmp_path / "dev" / v / "cases.jsonl").write_text(line() + "\n")
    assert cases.newest("dev", tmp_path).parent.name == "v10"
    with pytest.raises(cases.CaseError, match="no test set"):
        cases.newest("test", tmp_path)


def test_load_sorts_by_id_and_refuses_a_repeated_id(tmp_path):
    path = tmp_path / "dev" / "v1" / "cases.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(line(case_id="c-002") + "\n\n" + line(case_id="c-001", ticket_id="TKT-44047") + "\n")
    assert [c.case_id for c in cases.load(path)] == ["c-001", "c-002"]
    path.write_text(line() + "\n" + line() + "\n")
    with pytest.raises(cases.CaseError, match="used twice"):
        cases.load(path)


def test_append_adds_one_line_and_next_id_follows_the_largest(tmp_path):
    path = tmp_path / "dev" / "v1" / "cases.jsonl"
    cases.append(path, cases.parse(line()))
    cases.append(path, cases.parse(line(case_id="c-004", ticket_id="TKT-44047")))
    found = cases.load(path)
    assert [c.case_id for c in found] == ["c-001", "c-004"] and cases.next_id(found) == "c-005" and cases.next_id([]) == "c-001"


def test_counts_cover_every_stratum_even_when_empty():
    assert cases.counts([cases.parse(line())]) == {"common": 1, "rare": 0, "consequential": 0}
