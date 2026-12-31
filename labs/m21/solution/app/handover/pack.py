"""The handover pack: one index of what the customer is given, each item present or missing. Pure apart from reading files under `root`.

Nothing is made up: an item an earlier module produced and the learner did not write is listed as missing. Three items are required
(the runbook, the ownership table and a reverse demo that passed on this very runbook); the rest are listed either way.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import ownership

BASE = Path("deliverables") / "support"
PACK_DIR = BASE / "handover-pack"
HEADER = ("item", "module", "file", "status", "note")


@dataclass(frozen=True)
class Item:
    label: str
    module: str
    file: str
    kind: str | None      # the document kind its check uses, or None for a file with its own check
    required: bool = False


ITEMS = (
    Item("runbook", "module 21", "runbook.md", "runbook", True),
    Item("ownership table", "module 21", "ownership.toml", None, True),
    Item("reverse demo result", "module 21", "drill-result.json", None, True),
    Item("decision record", "module 13", "adr.md", "adr"),
    Item("incident review", "module 17", "pir.md", "pir"),
    Item("rollout proposal", "module 18", "rollout-plan.md", "rollout-plan"),
    Item("adoption report", "module 19", "adoption-report.md", "adoption-report"),
    Item("business case recommendation", "module 20", "recommendation.md", "recommendation"),
    Item("handover note (optional)", "module 21", "handover-note.md", "handover-note"),
)


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _drill_state(root: Path) -> tuple[bool, str]:
    f, rb = root / BASE / "drill-result.json", root / BASE / "runbook.md"
    if not f.is_file():
        return False, "not run yet: uv run python -m app.handover drill"
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return False, "the file cannot be read: run the drill again"
    if not rb.is_file() or data.get("runbook") != fingerprint(rb.read_text(encoding="utf-8")):
        return False, "it was for another version of the runbook: run the drill again"
    if not data.get("passed"):
        n = len(data.get("problems", []))
        return False, f"the last drill found {n} problem{'' if n == 1 else 's'}"
    return True, f"the drill passed {data.get('steps')} of {data.get('steps')} steps on this runbook"


def build(root: Path, check_doc: Callable[[str, str], list[str]]) -> list[dict]:
    """One dict per item: label, module, file, status (`present` or `missing`), note, required, ok. `check_doc(kind, text)` returns the
    sentences a document of that kind fails its check with (an empty list when it passes)."""
    rows = []
    for it in ITEMS:
        path = root / BASE / it.file
        present, note = path.is_file(), ""
        if it.file == "drill-result.json":
            present, note = _drill_state(root)
        elif present and it.file == "ownership.toml":
            try:
                found = ownership.problems(ownership.parse(path.read_text(encoding="utf-8")))
            except ValueError as e:
                found = [str(e)]
            note = "every thing has a Corvane owner and backup" if not found else f"{len(found)} problem{'' if len(found) == 1 else 's'}: run owners"
            present = not found
        elif present and it.kind:
            found = check_doc(it.kind, path.read_text(encoding="utf-8"))
            note = "passes its check" if not found else "does not pass its check yet"
            present = not found
        elif not present:
            note = "required" if it.required else "not written: leave it out on purpose or write it in its module"
        rows.append({"label": it.label, "module": it.module, "file": it.file, "status": "present" if present else "missing",
                     "note": note, "required": it.required, "ok": present})
    return rows


def table(rows: list[dict]) -> str:
    cells = [HEADER] + [(r["label"], r["module"], r["file"], r["status"], r["note"]) for r in rows]
    widths = [max(len(c[i]) for c in cells) for i in range(len(HEADER) - 1)]
    return "\n".join("  ".join(c[i].ljust(widths[i]) for i in range(len(widths))) + "  " + c[-1] for c in cells)


def index_markdown(rows: list[dict]) -> str:
    out = ["# Handover pack", "", "What Corvane is given, and what is not there yet. Nothing here is made up.", "",
           "| " + " | ".join(HEADER) + " |", "|" + "---|" * len(HEADER)]
    out += [f"| {r['label']} | {r['module']} | {r['file']} | {r['status']} | {r['note']} |" for r in rows]
    return "\n".join(out) + "\n"


def verdict(rows: list[dict]) -> tuple[bool, str]:
    need = [r for r in rows if r["required"]]
    bad = [r["label"] for r in need if not r["ok"]]
    other = [r for r in rows if not r["required"]]
    gone = sum(1 for r in other if not r["ok"])
    if bad:
        return False, f"{len(bad)} required item{'' if len(bad) == 1 else 's'} not ready ({', '.join(bad)})"
    return True, (f"{len(need)} required items present; {len(other) - gone} of {len(other)} other items present, "
                  f"{gone} listed as missing (not made up)")
