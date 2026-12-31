"""Rank the four options in your decision table. Usage: uv run python scripts/score_options.py [FILE]   (default: m6/options.csv)

Every option gets five scores from 1 to 5, and a higher score is always better for the customer:
  value        how much it helps          feasibility   how likely it works with what we have
  permissions  5 = needs no new access, 1 = needs access nobody has granted
  reversibility  5 = easy to undo, 1 = cannot be undone     error_cost  5 = a mistake is cheap, 1 = a mistake is costly
The table is refused if a score is empty, is not a whole number, or is outside 1 to 5.
Exit 0 pass, 1 refused, 2 file not found. The last line is PASS options, FAIL options: ... or SKIP options: ...
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

COLUMNS = ["value", "feasibility", "permissions", "reversibility", "error_cost"]


def load(path: Path) -> tuple[list[dict], list[str]]:
    """Return (rows with int scores, problems). A row with any problem is left out of rows."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in ["option", *COLUMNS] if c not in (reader.fieldnames or [])]
        if missing:
            return [], [f"column missing: {', '.join(missing)}"]
        raw = list(reader)
    rows, problems, seen = [], [], set()
    for r in raw:
        name = (r.get("option") or "").strip()
        if not name:
            problems.append("a row has no option name")
            continue
        if name in seen:
            problems.append(f"{name}: listed twice")
            continue
        seen.add(name)
        row, bad = {"option": name}, False
        for col in COLUMNS:
            text = (r.get(col) or "").strip()
            if not text:
                problems.append(f"{name}: {col} is empty, give it a score from 1 to 5")
                bad = True
            elif not text.isdigit() or not 1 <= int(text) <= 5:
                problems.append(f"{name}: {col} is {text!r}, it must be a whole number from 1 to 5")
                bad = True
            else:
                row[col] = int(text)
        if not bad:
            rows.append(row)
    return rows, problems


def rank(rows: list[dict]) -> list[dict]:
    """Highest total first; a tie goes to the higher value score, then to file order."""
    out = [dict(r, total=sum(r[c] for c in COLUMNS)) for r in rows]
    return sorted(out, key=lambda r: (-r["total"], -r["value"]))


def render(ranked: list[dict]) -> str:
    w = max(len(r["option"]) for r in ranked)
    lines = [f"{'rank':<5}{'option':<{w + 2}}{'val':>4}{'fea':>4}{'per':>4}{'rev':>4}{'err':>4}{'total':>7}  note"]
    for i, r in enumerate(ranked, 1):
        note = "blocked: needs access nobody has granted" if r["permissions"] == 1 else ""
        lines.append(f"{i:<5}{r['option']:<{w + 2}}{r['value']:>4}{r['feasibility']:>4}{r['permissions']:>4}"
                     f"{r['reversibility']:>4}{r['error_cost']:>4}{r['total']:>7}  {note}".rstrip())
    return "\n".join(lines)


def main() -> int:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "m6/options.csv")
    if not path.is_file():
        print(f"SKIP options: {path} not found. Create it with: make restore-m6")
        return 2
    rows, problems = load(path)
    if problems:
        for p in problems:
            print(f"  {p}")
        print(f"FAIL options: {len(problems)} problem{'s' if len(problems) != 1 else ''} in {path.name}, fix the lines above")
        return 1
    print(render(rank(rows)))
    print("PASS options")
    return 0


if __name__ == "__main__":
    sys.exit(main())
