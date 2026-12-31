"""Assemble the case study repository from your engagement files and the seeded data of the practice ERP. No service, no network.

The builder reads four named files from deliverables/purchasing/ (see sources.py) and writes a new folder. It never copies anything else, and it refuses to
write a file whose name looks like a secret. The figures come from mocks/erp/seed.py, the same seed the practice ERP serves.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..metrics.report import table
from ..practical import accept, measures
from ..reuse import profile
from . import figures, rules, sources

HERE = Path(__file__).parent


class BuildError(Exception):
    """The repository could not be built; the message says what to do."""


def first_sentence(text: str, fallback: str) -> str:
    text = " ".join(text.split())
    return re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0] if text else fallback


def limits_text(profile_file: Path, orders: list[dict]) -> str:
    d = profile.read_dict(profile_file)
    if profile.problems(d):
        raise BuildError(f"the profile erp has {profile.summary(d)}. Fix it first: uv run python -m app.practical profile erp")
    p = profile.from_dict(d, "erp")
    used = {"id": p.id_field, "title": p.title_field, "status": p.status_field, "modified_at": p.time_field, "created_at": p.created_field,
            "kind": p.kind_field, "account": p.account_field}
    rows = measures.field_carry(orders, used)
    lost = [f for f, c, _ in rows if c == "-"]
    return ("Where reuse stops, counted from the seeded purchase orders with the profile in erp-profile.toml (no service was used)\n\n"
            + table(["field of an ERP record", "becomes", "different values"], [[f, c, str(n)] for f, c, n in rows]) + "\n"
            + f"Reuse stops here: {len(lost)} of {len(rows)} fields of an ERP record do not reach the canonical record: {', '.join(lost)}\n")


def decisions_text(acceptance: str, plan: str) -> str:
    a, b = accept.sections(acceptance), accept.sections(plan)
    entries = [
        ("D1", first_sentence(a.get("decision to improve", ""), "(write the decision to improve here)"), "evidence/acceptance-test.md"),
        ("D2", first_sentence(a.get("unit of measure", ""), "(write how quantities are counted here)"), "evidence/acceptance-test.md"),
        ("D3", "Reuse this component: " + first_sentence(b.get("reused component", ""), "(write the reused component here)"), "evidence/plan-12h.md"),
        ("D4", "State where reuse stops: " + first_sentence(b.get("where reuse stops", ""), "(write where reuse stops here)"), "evidence/limits.txt"),
    ]
    out = ["# Decision log", "",
           "One entry for each choice: what was decided, why, and the file in this repository that shows it. The reasons are yours to write.", ""]
    for key, decision, evidence in entries:
        out += [f"## {key}", f"Decision: {decision}", "Why: <!-- One or two sentences: why this and not another choice. -->", f"Evidence: {evidence}", ""]
    return "\n".join(out)


def readme_text(acceptance: str, plan: str) -> str:
    a, b = accept.sections(acceptance), accept.sections(plan)
    decision = first_sentence(a.get("decision to improve", ""), "(write the decision to improve here)")
    reused = first_sentence(b.get("reused component", ""), "(write the reused component here)")
    problem = (f"{decision} The acceptance test in evidence/acceptance-test.md says how it is measured: a measure the data can show today, today's figure "
               "and how far it must fall.")
    built = "\n".join([
        "- `data/`: the 28 days of warehouse counts and the purchase orders of the practice ERP, as seeded files.",
        "- `outcomes.csv`: two counted figures, each with a simulated figure beside it and the assumption it rests on (`assumptions.json`).",
        "- `evidence/`: the acceptance test, the plan, the profile of the third source and the fields that do not reach the canonical record.",
        "- `decisions.md`: why each choice was made, with the file that shows it.",
        "- `reproduce.py`: recounts everything from `data/` and checks `outcomes.csv`.",
        f"- Reused from the earlier engagement: {reused}"])
    return (HERE / "readme.template.md").read_text(encoding="utf-8").replace("{{problem}}", problem).replace("{{built}}", built)


def build(root: Path, into: Path) -> list[tuple[str, str]]:
    """Write the repository into `into`. Returns (file, what it is) for each file written."""
    root, into = Path(root), Path(into)
    plan = sources.plan(root)
    missing = sources.missing_required(plan)
    if missing:
        raise BuildError("these files are not in deliverables/purchasing/: " + ", ".join(s.path for s in missing)
                         + ". Run make restore-m24 to fill them from the module 23 reference, or finish module 23 first.")
    if into.exists():
        raise BuildError(f"{into.as_posix()} already exists. Remove it first (rm -rf {into.as_posix()}) so nothing of an older build is left behind.")
    try:
        from mocks.erp import seed
    except ImportError as e:   # run from labs/fde-lab/ so the seed file is on the path
        raise BuildError(f"the seed of the practice ERP cannot be read ({e}). Run this from labs/fde-lab/.")
    texts = {s.path: (root / "deliverables" / "purchasing" / s.path).read_text(encoding="utf-8") for s in plan if s.status == "use"}
    snapshots, orders = seed.snapshots(), seed.purchase_orders()
    percent = rules.load()["assumption_percent"]
    target = figures.target_from(texts["acceptance-test.md"])
    files = {
        "README.md": (readme_text(texts["acceptance-test.md"], texts["plan-12h.md"]), "the story: you write Background, Outcomes and Limits"),
        "decisions.md": (decisions_text(texts["acceptance-test.md"], texts["plan-12h.md"]), "four decisions from your files: you write the reasons"),
        "outcomes.csv": (figures.to_csv(figures.outcome_rows(snapshots, orders, percent, target)), "two counted figures, each with its simulated figure"),
        "assumptions.json": (json.dumps({figures.KEY: percent, "note": "An assumption of this case study, not a measurement: the share of reorders an agent "
                                         "would have flagged one reorder cycle earlier."}, indent=2) + "\n", "the one assumption behind the simulated figures"),
        "data/warehouse_counts.csv": (figures.snapshots_csv(snapshots), "the seeded warehouse counts of the practice ERP"),
        "data/purchase_orders.csv": (figures.orders_csv(orders), "the seeded purchase orders of the practice ERP"),
        "evidence/limits.txt": (limits_text(root / "deliverables" / "purchasing" / "profiles" / "erp.toml", orders), "where reuse stops, counted from the seed"),
        "reproduce.py": ((HERE / "reproduce.template.py").read_text(encoding="utf-8"), "recounts the figures from data/ and checks outcomes.csv"),
        ".gitignore": ((HERE / "gitignore.template").read_text(encoding="utf-8"), "what git leaves out of every commit"),
    }
    for s in plan:
        if s.status == "use":
            files[s.target] = (texts[s.path], s.use + " (copied from your working folder)")
    secret = [name for name in files if sources.is_secret_name(name)]
    if secret:
        raise BuildError("refusing to write " + ", ".join(secret) + ": the name looks like a secret")
    written = []
    for name in sorted(files):
        text, what = files[name]
        target_file = into / name
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text(text, encoding="utf-8")
        written.append((name, what))
    return written
