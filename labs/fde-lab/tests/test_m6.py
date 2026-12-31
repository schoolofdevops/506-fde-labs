"""Module 6: the options table, its check, and the pilot-agreement document kinds. All synthetic, offline."""
import importlib.util
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


so = _load("score_options")
c6 = _load("check_m6")

HEAD = "option,value,feasibility,permissions,reversibility,error_cost\n"


def write(tmp_path, body):
    p = tmp_path / "options.csv"
    p.write_text(HEAD + body, encoding="utf-8")
    return p


def test_ranks_by_total_then_value(tmp_path):
    p = write(tmp_path, "a,3,3,3,3,3\nb,5,2,2,3,3\nc,4,4,4,4,4\n")
    rows, problems = so.load(p)
    assert problems == []
    assert [r["option"] for r in so.rank(rows)] == ["c", "b", "a"]  # 20, 15 vs 15: b has the higher value


def test_empty_score_is_refused(tmp_path):
    rows, problems = so.load(write(tmp_path, "a,3,3,,3,3\n"))
    assert any("a" in x and "permissions" in x and "empty" in x for x in problems)


def test_out_of_range_and_text_scores_are_refused(tmp_path):
    _, problems = so.load(write(tmp_path, "a,6,3,3,3,3\nb,0,3,3,3,3\nc,x,3,3,3,3\n"))
    assert len(problems) == 3 and all("1 to 5" in x for x in problems)


def test_missing_column_or_duplicate_option_is_refused(tmp_path):
    p = tmp_path / "o.csv"
    p.write_text("option,value\na,3\n", encoding="utf-8")
    assert so.load(p)[1] and "column" in so.load(p)[1][0]
    _, problems = so.load(write(tmp_path, "a,3,3,3,3,3\na,3,3,3,3,3\n"))
    assert any("twice" in x for x in problems)


def test_main_exit_codes_and_last_line(tmp_path, capsys, monkeypatch):
    good = write(tmp_path, "a,3,3,3,3,3\n")
    monkeypatch.setattr("sys.argv", ["x", str(good)])
    assert so.main() == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert out[-1] == "PASS options" and "a" in out[0] + out[1] + out[2]
    bad = write(tmp_path, "a,3,3,,3,3\n")
    monkeypatch.setattr("sys.argv", ["x", str(bad)])
    assert so.main() == 1
    assert capsys.readouterr().out.strip().splitlines()[-1].startswith("FAIL options:")
    monkeypatch.setattr("sys.argv", ["x", str(tmp_path / "nope.csv")])
    assert so.main() == 2
    assert capsys.readouterr().out.strip().startswith("SKIP options")


def test_blocked_marker_when_permissions_is_one(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("sys.argv", ["x", str(write(tmp_path, "a,5,2,1,1,1\n"))])
    so.main()
    assert "blocked" in capsys.readouterr().out


def test_reference_options_rank_search_first_and_ceo_view_ranks_autonomous_first():
    ref, _ = so.load(ROOT.parent / "m6" / "solution" / "options.csv")
    ceo, _ = so.load(ROOT.parent / "m6" / "solution" / "options-ceo.csv")
    assert so.rank(ref)[0]["option"] == "better search interface"
    assert so.rank(ceo)[0]["option"] == "autonomous resolution"
    assert [r["option"] for r in so.rank(ref)][-1] == "autonomous resolution"


def test_start_file_has_an_empty_autonomous_row():
    _, problems = so.load(ROOT.parent / "m6" / "start" / "options.csv")
    assert problems and all("autonomous resolution" in p for p in problems)


# ---- document kinds -------------------------------------------------------

@pytest.fixture
def pack(tmp_path, monkeypatch):
    shutil.copytree(ROOT / "packs" / "support", tmp_path / "packs" / "support")
    monkeypatch.setenv("FDE_LAB_ROOT", str(tmp_path))
    return tmp_path


def _check(kind, text):
    from fieldkit import docs
    return docs.check_text(docs.load_spec("support", kind), text)


GOOD = Path(ROOT.parent / "m6" / "solution" / "pilot-agreement.md")


def test_reference_agreement_passes_and_bad_one_is_rejected(pack):
    assert _check("pilot-agreement", GOOD.read_text()).ok
    res = _check("pilot-agreement", (ROOT.parent / "m6" / "bad" / "pilot-agreement.md").read_text())
    assert not res.ok and any("percentage" in p for p in res.problems)


@pytest.mark.parametrize("sentence", [
    "We will resolve 50% of tickets.", "The agent will auto-close 40 percent of tickets.",
    "Automatically resolves half of the tickets in scope at 30%.",
])
def test_promise_of_a_percentage_is_forbidden(pack, sentence):
    text = GOOD.read_text() + "\n" + sentence + "\n"
    assert any("percentage" in p for p in _check("pilot-agreement", text).problems)


def test_commitment_type_must_be_one_of_four(pack):
    import re
    text = re.sub(r"(## Commitment type\n+)\S+", r"\1launch", GOOD.read_text())
    assert any("must be one of" in p for p in _check("pilot-agreement", text).problems)


def test_new_agreement_is_created_and_fails_while_empty(pack):
    from fieldkit.cli import main
    assert main(["doc", "new", "pilot-agreement", "support"]) == 0
    assert main(["doc", "check", "pilot-agreement", "support"]) == 1


def test_optional_kinds_exist_and_references_pass(pack):
    for kind in ("sponsor-pitch", "auto-closure-reply"):
        assert not _check(kind, "# x\n").ok
        assert _check(kind, (ROOT.parent / "m6" / "solution" / f"{kind}.md").read_text()).ok


def test_messages_are_served(pack, capsys):
    from fieldkit.cli import main
    assert main(["message", "support", "pilot-request"]) == 0
    assert "50" in capsys.readouterr().out
    assert main(["message", "support", "auto-closure"]) == 0


# ---- the combined check ---------------------------------------------------

def run_check(monkeypatch, capsys, folder):
    monkeypatch.setattr("sys.argv", ["check_m6.py", str(folder)])
    code = c6.main()
    return code, capsys.readouterr().out.strip().splitlines()


def test_check_passes_with_references(pack, monkeypatch, capsys, tmp_path):
    (pack / "deliverables" / "support").mkdir(parents=True)
    shutil.copy(GOOD, pack / "deliverables" / "support" / "pilot-agreement.md")
    folder = tmp_path / "m6"
    folder.mkdir()
    shutil.copy(ROOT.parent / "m6" / "solution" / "options.csv", folder / "options.csv")
    code, out = run_check(monkeypatch, capsys, folder)
    assert code == 0 and out[-1] == "PASS m6-pilot"


def test_check_fails_when_autonomous_still_ranks_first(pack, monkeypatch, capsys, tmp_path):
    (pack / "deliverables" / "support").mkdir(parents=True)
    shutil.copy(GOOD, pack / "deliverables" / "support" / "pilot-agreement.md")
    folder = tmp_path / "m6"
    folder.mkdir()
    shutil.copy(ROOT.parent / "m6" / "solution" / "options-ceo.csv", folder / "options.csv")
    code, out = run_check(monkeypatch, capsys, folder)
    assert code == 1 and out[-1].startswith("FAIL m6-pilot:") and "options" in out[-1]


def test_check_skips_when_a_file_is_missing(pack, monkeypatch, capsys, tmp_path):
    code, out = run_check(monkeypatch, capsys, tmp_path)
    assert code == 2 and out[-1].startswith("SKIP m6-pilot")
