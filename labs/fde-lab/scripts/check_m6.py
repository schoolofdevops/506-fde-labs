"""Check the module 6 work. Usage: uv run python scripts/check_m6.py [DIR]   (default: m6)

It reads DIR/options.csv and deliverables/support/pilot-agreement.md. It edits nothing.
Exit 0 pass, 1 fail, 2 cannot tell (a file is missing). The last line is PASS m6-pilot, FAIL m6-pilot: ... or SKIP m6-pilot: ...
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fieldkit import docs  # noqa: E402
from fieldkit.paths import lab_root  # noqa: E402

_spec = importlib.util.spec_from_file_location("score_options", ROOT / "scripts" / "score_options.py")
so = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(so)

AUTONOMOUS = "autonomous resolution"


def options_problem(path: Path) -> str:
    rows, problems = so.load(path)
    if problems:
        return problems[0] + (f" (and {len(problems) - 1} more)" if len(problems) > 1 else "")
    ranked = so.rank(rows)
    auto = next((r for r in ranked if r["option"].lower() == AUTONOMOUS), None)
    if auto is None:
        return f"the row {AUTONOMOUS!r} is missing"
    if ranked[0] is auto:
        return "autonomous resolution still ranks first: score it again with what discovery found (no write access, restricted audiences, no baseline)"
    if auto["permissions"] > 2:
        return f"autonomous resolution scores {auto['permissions']} for permissions, but no write access exists this week"
    return ""


def agreement_problem(text: str) -> str:
    res = docs.check_text(docs.load_spec("support", "pilot-agreement"), text)
    if not res.ok:
        return "; ".join(res.problems)
    secs = docs._sections(docs._COMMENT.sub("", text))
    i = docs._find(secs, "Success criteria")
    body = " ".join(docs._content(docs._body(secs, i)))
    if not re.search(r"\d", body):
        return "success criteria has no number in it, so nobody could tell whether it was met"
    return ""


def main() -> int:
    folder = (ROOT / (sys.argv[1] if len(sys.argv) > 1 else "m6")).resolve()
    opt = folder / "options.csv"
    agr = lab_root() / "deliverables" / "support" / "pilot-agreement.md"
    if not opt.is_file():
        print(f"SKIP m6-pilot: {opt.name} not found in {folder.name}/. Create it with: make restore-m6")
        return 2
    if not agr.is_file():
        print("SKIP m6-pilot: pilot-agreement.md not found. Create it with: uv run fde doc new pilot-agreement support")
        return 2
    problems: list[str] = []
    for name, why, good in [
        ("options", options_problem(opt), "scores are complete and autonomous resolution no longer ranks first"),
        ("agreement", agreement_problem(agr.read_text(encoding="utf-8")), "all seven fields filled, no percentage promised, success criteria has a number"),
    ]:
        print(f"{'PASS' if not why else 'FAIL'} {name:<10} {good if not why else why}")
        if why:
            problems.append(name)
    if problems:
        print(f"FAIL m6-pilot: not yet right: {', '.join(problems)}")
        return 1
    print("PASS m6-pilot")
    return 0


if __name__ == "__main__":
    sys.exit(main())
