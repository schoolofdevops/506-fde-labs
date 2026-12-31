"""The pure parts of scripts/check_m5.py, and its SKIP behaviour when the database is down."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("check_m5", ROOT / "scripts" / "check_m5.py")
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


def test_parse_csv_reads_rows_by_column_name():
    rows = c.parse_csv("category,tickets\nbilling,12\nhow_to,3\n")
    assert rows == [{"category": "billing", "tickets": "12"}, {"category": "how_to", "tickets": "3"}]


def test_rows_match_ignores_order_and_small_rounding():
    ref = [{"category": "a", "x": 10.0}, {"category": "b", "x": 2.5}]
    got = [{"category": "b", "x": "2.5"}, {"category": "a", "x": "10.1"}]
    assert c.rows_match(got, ref, ["x"]) == ""
    assert "x" in c.rows_match([{"category": "a", "x": "99"}, {"category": "b", "x": "2.5"}], ref, ["x"])


def test_rows_match_reports_missing_column_and_category():
    ref = [{"category": "a", "x": 1.0}]
    assert "column x" in c.rows_match([{"category": "a"}], ref, ["x"])
    assert "category a" in c.rows_match([{"category": "z", "x": "1"}], ref, ["x"])


def test_mermaid_blocks_are_counted():
    text = "## Current\n```mermaid\nflowchart LR\n A-->B\n```\n## Proposed\n```mermaid\nflowchart LR\n C-->D\n```\n"
    assert c.mermaid_blocks(text) == 2
    assert c.mermaid_blocks("```\nflowchart\n```") == 0


def test_bottleneck_needs_a_real_median():
    medians = {130, 72, 179}
    assert c.bottleneck_ok("The median queue wait is 130 minutes for data export", medians)
    assert not c.bottleneck_ok("Queue wait is the bottleneck", medians)
    assert not c.bottleneck_ok("The wait is 5 minutes", medians)


def test_skips_with_exit_2_when_database_is_down(monkeypatch, capsys, tmp_path):
    (tmp_path / "01_by_category.sql").write_text("select 1;")
    (tmp_path / "02_medians_and_gaps.sql").write_text("select 1;")
    monkeypatch.setattr(c, "database_ready", lambda: False)
    monkeypatch.setattr("sys.argv", ["check_m5.py", str(tmp_path)])
    assert c.main() == 2
    assert capsys.readouterr().out.strip().startswith("SKIP m5-bottleneck")


def test_skips_when_sql_files_are_missing(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(c, "database_ready", lambda: True)
    monkeypatch.setattr("sys.argv", ["check_m5.py", str(tmp_path)])
    assert c.main() == 2
    assert "SKIP m5-bottleneck" in capsys.readouterr().out
