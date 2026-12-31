"""The ownership table and the handover pack (module 21). Pure: nothing is running; the pack tests use a scratch folder."""
import json
from pathlib import Path

from app.ai import switches
from app.handover import ownership, pack
from app.observe.rules import DECISIONS

DEFAULT = Path(ownership.__file__).with_name("ownership.default.toml")


def rows() -> list[ownership.Row]:
    return ownership.parse(DEFAULT.read_text(encoding="utf-8"))


def test_the_starting_table_has_a_row_for_everything_the_application_has():
    assert len(rows()) == 10
    assert sorted(r.name.lower() for r in rows()) == sorted(n.lower() for n in ownership.required())


def test_the_switch_names_here_are_the_ones_the_application_has():
    assert ownership.SWITCHES == switches.NAMES


def test_the_starting_table_names_a_vendor_person_twice():
    found = ownership.problems(rows())
    assert len(found) == 2
    assert any(p.startswith("scheduled ticket sync: the owner, dmitri, works for Quillstone") for p in found)
    assert any(p.startswith("EXTERNAL_MODEL_CALLS switch: the backup, dmitri") for p in found)


def test_a_table_with_the_two_rows_corrected_has_no_problem():
    fixed = [ownership.Row(r.name, r.kind, "kenji" if r.owner == "dmitri" else r.owner, "kenji" if r.backup == "dmitri" else r.backup, r.reached)
             for r in rows()]
    assert ownership.problems(fixed) == []


def test_an_alert_whose_owner_differs_from_the_one_its_message_names_is_a_problem():
    changed = [ownership.Row(r.name, r.kind, "tomas" if r.name == "latency alert" else r.owner, r.backup, r.reached) for r in rows()]
    found = [p for p in ownership.problems(changed) if p.startswith("latency alert")]
    assert found == [f"latency alert: the alert message names {DECISIONS['latency']['owner']} as owner and the table says tomas"]


def test_a_thing_with_no_row_the_same_person_twice_and_no_way_to_reach_them_are_each_said():
    short = [r for r in rows() if r.name != "runbook"]
    short = [ownership.Row("availability alert", "alert", "kenji", "kenji", "") if r.name == "availability alert" else r for r in short]
    found = ownership.problems(short)
    assert "runbook: the application has it and the table has no row for it" in found
    assert "availability alert: the owner and the backup are the same person" in found
    assert "availability alert: nothing says how to reach kenji" in found


def test_a_name_that_is_not_a_known_person_is_not_taken_for_a_customer_person():
    odd = [ownership.Row(r.name, r.kind, "somebody" if r.name == "runbook" else r.owner, r.backup, r.reached) for r in rows()]
    assert "runbook: the owner, somebody, is not a known Corvane person" in ownership.problems(odd)


def test_the_table_prints_with_a_header_row_aligned_columns_and_no_trailing_space():
    lines = ownership.render(rows()).splitlines()
    assert lines[0].split("  ")[0] == "thing" and lines[0].endswith("reached") and len(lines) == 11
    assert all(l == l.rstrip() for l in lines)
    starts = {l.index("  alert  ") for l in lines[1:4]}
    assert len(starts) == 1


def test_a_file_that_is_not_toml_is_one_sentence():
    try:
        ownership.parse("not toml [")
    except ValueError as e:
        assert str(e).startswith("the ownership file cannot be read")
    else:
        raise AssertionError("no error")


def fake_check(kind: str, text: str) -> list[str]:
    return [] if "ok" in text else ["no"]


def lay_out(root: Path, **files: str) -> None:
    base = root / pack.BASE
    base.mkdir(parents=True)
    for name, text in files.items():
        (base / name.replace("__", ".")).write_text(text, encoding="utf-8")


def test_a_pack_with_nothing_lists_every_item_as_missing_and_is_not_ready(tmp_path):
    out = pack.build(tmp_path, fake_check)
    assert [r["status"] for r in out] == ["missing"] * 9
    ok, text = pack.verdict(out)
    assert not ok and "3 required items not ready" in text


def test_the_pack_counts_what_exists_and_lists_the_rest_as_missing_without_making_them_up(tmp_path):
    runbook_text = "ok runbook"
    lay_out(tmp_path, runbook__md=runbook_text, ownership__toml=DEFAULT.read_text(encoding="utf-8").replace("dmitri", "kenji"))
    base = tmp_path / pack.BASE
    (base / "drill-result.json").write_text(json.dumps({"runbook": pack.fingerprint(runbook_text), "passed": True, "problems": [], "steps": 11}), encoding="utf-8")
    out = {r["label"]: r for r in pack.build(tmp_path, fake_check)}
    assert [out[k]["status"] for k in ("runbook", "ownership table", "reverse demo result")] == ["present"] * 3
    assert out["reverse demo result"]["note"] == "the drill passed 11 of 11 steps on this runbook"
    assert all(out[k]["status"] == "missing" for k in ("decision record", "incident review", "rollout proposal", "adoption report", "handover note (optional)"))
    ok, text = pack.verdict(list(out.values()))
    assert ok and text == "3 required items present; 0 of 6 other items present, 6 listed as missing (not made up)"


def test_a_drill_result_for_another_version_of_the_runbook_does_not_count(tmp_path):
    lay_out(tmp_path, runbook__md="ok runbook")
    (tmp_path / pack.BASE / "drill-result.json").write_text(json.dumps({"runbook": "000000000000", "passed": True, "steps": 11, "problems": []}), encoding="utf-8")
    row = next(r for r in pack.build(tmp_path, fake_check) if r["label"] == "reverse demo result")
    assert row["status"] == "missing" and "another version of the runbook" in row["note"]


def test_a_document_that_fails_its_check_is_not_called_present(tmp_path):
    lay_out(tmp_path, runbook__md="draft", pir__md="ok review")
    out = {r["label"]: r for r in pack.build(tmp_path, fake_check)}
    assert out["runbook"]["status"] == "missing" and out["runbook"]["note"] == "does not pass its check yet"
    assert out["incident review"]["status"] == "present"


def test_the_index_has_a_header_row_and_a_row_for_each_item(tmp_path):
    out = pack.build(tmp_path, fake_check)
    lines = pack.index_markdown(out).splitlines()
    assert "| item | module | file | status | note |" in lines and len([l for l in lines if l.startswith("| ")]) == 10
    table = pack.table(out).splitlines()
    assert table[0].startswith("item") and all(l == l.rstrip() for l in table)
