"""Check the module 5 work. Usage: uv run python scripts/check_m5.py [DIR]   (default: m5)

It runs your two .sql files against the lab database (through `docker compose exec`), compares what they
print with a reference query, and reads your workflow document. It edits nothing.
Exit 0 pass, 1 fail, 2 cannot tell (the database is not running, or a file is missing).
The last line is PASS m5-bottleneck or FAIL m5-bottleneck: ... or SKIP m5-bottleneck: ...
"""
from __future__ import annotations

import csv
import io
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fieldkit import docs  # noqa: E402
from fieldkit.paths import lab_root  # noqa: E402

PSQL = ["docker", "compose", "exec", "-T", "postgres", "psql", "-U", "lab", "-d", "fde", "--csv", "-v", "ON_ERROR_STOP=1"]
AVG_SQL = """
SELECT t.category, count(*) AS tickets,
       round(avg(s.queue_minutes), 1) AS avg_queue_min,
       round(avg(s.evidence_minutes + s.reply_minutes), 1) AS avg_active_min,
       round(100.0 * count(*) FILTER (WHERE r.ticket_id IS NOT NULL) / count(*), 1) AS reopen_pct,
       round(coalesce(sum(h.n), 0)::numeric / count(*), 2) AS handoffs_per_ticket
FROM customer.tickets t JOIN customer.time_spent s USING (ticket_id)
LEFT JOIN (SELECT DISTINCT ticket_id FROM customer.ticket_events WHERE kind = 'reopen') r USING (ticket_id)
LEFT JOIN (SELECT ticket_id, count(*) AS n FROM customer.ticket_events WHERE kind = 'handoff' GROUP BY 1) h USING (ticket_id)
GROUP BY t.category;
"""
MED_SQL = """
SELECT t.category,
       round((percentile_cont(0.5) WITHIN GROUP (ORDER BY s.queue_minutes))::numeric, 1) AS median_queue_min,
       round((percentile_cont(0.5) WITHIN GROUP (ORDER BY s.evidence_minutes + s.reply_minutes))::numeric, 1) AS median_active_min,
       count(*) FILTER (WHERE t.status IN ('resolved', 'closed') AND t.first_response_at IS NULL) AS resolved_without_first_response
FROM customer.tickets t JOIN customer.time_spent s USING (ticket_id)
GROUP BY t.category;
"""


def parse_csv(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def rows_match(got: list[dict], ref: list[dict], numeric: list[str], tol: float = 0.15) -> str:
    """Return '' when every reference category is present with the right numbers, else a short reason."""
    by = {r.get("category"): r for r in got}
    for r in ref:
        cat = r["category"]
        if cat not in by:
            return f"category {cat} is missing"
        for col in numeric:
            if col not in by[cat]:
                return f"column {col} is missing"
            try:
                value = float(by[cat][col])
            except (TypeError, ValueError):
                return f"column {col} for {cat} is not a number"
            if abs(value - float(r[col])) > tol:
                return f"{col} for {cat} is {by[cat][col]}, expected {r[col]}"
    return ""


def mermaid_blocks(text: str) -> int:
    return len(re.findall(r"^```mermaid\s*$", text, re.M))


def bottleneck_ok(text: str, medians: set[int]) -> bool:
    nums = {int(n) for n in re.findall(r"\d+", text)}
    return bool(nums & medians)


def database_ready() -> bool:
    try:
        p = subprocess.run(PSQL[:5] + ["pg_isready", "-U", "lab", "-d", "fde"], cwd=ROOT, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return p.returncode == 0


def run_sql(sql: str) -> list[dict]:
    p = subprocess.run(PSQL, cwd=ROOT, input=sql, capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout).strip().splitlines()[-1] if (p.stderr or p.stdout).strip() else "psql failed")
    return parse_csv(p.stdout)


def main() -> int:
    folder = (ROOT / (sys.argv[1] if len(sys.argv) > 1 else "m5")).resolve()
    f1, f2 = folder / "01_by_category.sql", folder / "02_medians_and_gaps.sql"
    if not f1.is_file() or not f2.is_file():
        print(f"SKIP m5-bottleneck: 01_by_category.sql and 02_medians_and_gaps.sql not found in {folder.name}/")
        return 2
    if not database_ready():
        print("SKIP m5-bottleneck: the database is not running. Start it with: make db-up")
        return 2
    ref_avg, ref_med = run_sql(AVG_SQL), run_sql(MED_SQL)
    problems: list[str] = []

    def part(name: str, why: str, good: str) -> None:
        print(f"{'PASS' if not why else 'FAIL'} {name:<10} {good if not why else why}")
        if why:
            problems.append(name)

    def attempt(path: Path, ref, cols, name, good):
        try:
            got = run_sql(path.read_text(encoding="utf-8"))
        except RuntimeError as e:  # the learner's SQL stopped: a failure of the work, not of the environment
            part(name, f"{path.name} stopped with: {e}", good)
            return
        part(name, rows_match(got, ref, cols) if got else f"{path.name} printed no rows", good)

    attempt(f1, ref_avg, ["tickets", "avg_queue_min", "avg_active_min", "reopen_pct", "handoffs_per_ticket"], "averages", "averages, reopens and handoffs match for all categories")
    attempt(f2, ref_med, ["median_queue_min", "median_active_min"], "medians", "medians match for all categories")
    attempt(f2, ref_med, ["resolved_without_first_response"], "gaps", "resolved tickets with no first response counted")
    doc = folder / "workflow.md"
    if not doc.is_file():
        doc = lab_root() / "deliverables" / "support" / "workflow.md"
    if not doc.is_file():
        part("workflow", "workflow.md not found; create it with: uv run fde doc new workflow support", "")
    else:
        text = doc.read_text(encoding="utf-8")
        res = docs.check_text(docs.load_spec("support", "workflow"), text)
        medians = {round(float(r["median_queue_min"])) + d for r in ref_med for d in (-1, 0, 1)}
        why = "; ".join(res.problems)
        if not why and mermaid_blocks(text) < 2:
            why = f"the document has {mermaid_blocks(text)} Mermaid drawing, it needs 2 (current and proposed)"
        if not why and not bottleneck_ok(docs_section(text, "Bottleneck"), medians):
            why = "the bottleneck does not give one of the median queue times from your query"
        part("workflow", why, "two drawings and a bottleneck with its number")
    if problems:
        print(f"FAIL m5-bottleneck: not yet right: {', '.join(problems)}")
        return 1
    print("PASS m5-bottleneck")
    return 0


def docs_section(text: str, title: str) -> str:
    secs = docs._sections(docs._COMMENT.sub("", text))
    i = docs._find(secs, title)
    return " ".join(docs._content(docs._body(secs, i))) if i is not None else ""


if __name__ == "__main__":
    sys.exit(main())
