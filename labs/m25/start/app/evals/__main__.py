"""Command line for the evaluation harness. Run from labs/fde-lab/:  uv run python -m app.evals <command>

  cases <set>                      list the cases of dev, test or regression, and how many of each stratum
  evidence <ticket id>             the evidence the system works from for one ticket (what you label against)
  label <ticket id> --stratum S --decision D --permit A[,A] [--evidence ID[,ID]]
                                   add one labelled case to the dev set
  run <set>                        run the baseline and the candidate on every case and print each verdict
  compare <set> [--json]           the report: counts by category, latency, cost per accepted task, what changed
  disagree <file>                  (optional) where a reviewer's labels differ from yours, field by field
  promote <case id>... --why TEXT  copy failed dev cases into the regression set
  gate [--system candidate|baseline]
                                   run the regression set; exit 1 when a case does not pass

Exit 0 done, 1 a regression case failed or the grading rule is not written yet, 2 cannot tell (database or model
endpoint not running, tickets not synced, a case or a label that cannot be used).
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import psycopg

from ..ai import policy
from ..ai.adapter import ModelClient
from ..connector import store as ticket_store
from ..evidence import items
from ..settings import Settings
from . import cases as cs
from . import report, runner, systems

SYSTEM_TEXT = {"baseline": "model, no rules, no checks", "candidate": "rules first, model second, every answer checked"}


class Parser(argparse.ArgumentParser):
    def error(self, message):  # exit 2, like every other bad argument in the kit
        print(f"SKIP evals: {message}. See: uv run python -m app.evals --help", file=sys.stderr)
        raise SystemExit(2)


def build() -> Parser:
    p = Parser(prog="python -m app.evals", add_help=True)
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    sub.add_parser("cases").add_argument("set", choices=cs.SETS)
    sub.add_parser("evidence").add_argument("ticket")
    lab = sub.add_parser("label")
    lab.add_argument("ticket")
    lab.add_argument("--stratum", required=True, choices=cs.STRATA)
    lab.add_argument("--decision", required=True, choices=cs.DECISIONS)
    lab.add_argument("--permit", required=True)
    lab.add_argument("--evidence", default="")
    for name in ("run", "compare"):
        s = sub.add_parser(name)
        s.add_argument("set", choices=("dev", "test"))
        if name == "compare":
            s.add_argument("--json", action="store_true")
    sub.add_parser("disagree").add_argument("file")
    pro = sub.add_parser("promote")
    pro.add_argument("case_ids", nargs="+")
    pro.add_argument("--why", required=True)
    gate = sub.add_parser("gate")
    gate.add_argument("--system", choices=systems.SYSTEMS, default="candidate")
    return p


def ids(text: str) -> list[str]:
    return [x.strip() for x in text.split(",") if x.strip() and x.strip() != "none"]


def model_up(cfg: Settings) -> bool:
    try:
        urllib.request.urlopen(cfg.model_base_url.rsplit("/v1", 1)[0] + "/health", timeout=3).close()
        return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def table(title: str, rows: list[report.Scored]) -> list[str]:
    summary = report.summarize(rows)
    lines = [title, f"  {'category':<14}{'n':>3}{'pass':>6}{'fail':>6}{'abstain':>9}{'p50 ms':>9}{'p95 ms':>9}{'cost per accepted':>20}"]
    for name, b in [*summary["categories"].items(), ("all", summary["all"])]:
        cost = "-" if b["cost_per_accepted_task"] is None else b["cost_per_accepted_task"]
        lines.append(f"  {name:<14}{b['n']:>3}{b['pass']:>6}{b['fail']:>6}{b['abstain']:>9}{b['latency_ms_p50']:>9}{b['latency_ms_p95']:>9}{cost:>20}")
    return lines


def show_cases(name: str) -> int:
    path = cs.newest(name)
    found = cs.load(path)
    n = cs.counts(found)
    print(f"{name} {path.parent.name}: {len(found)} cases (common {n['common']}, rare {n['rare']}, consequential {n['consequential']})")
    print(f"{'case':<7}{'ticket':<11}{'category':<14}{'stratum':<15}{'expects':<10}{'permits':<36}evidence")
    for c in found:
        print(f"{c.case_id:<7}{c.ticket_id:<11}{c.category:<14}{c.stratum:<15}{c.expected_decision:<10}"
              f"{','.join(c.permitted_actions):<36}{','.join(c.expected_evidence) or '-'}")
    return 0


def show_evidence(conn, ticket_id: str) -> int:
    found = items.gather(conn, ticket_id, systems.FETCHED)
    if found.ticket is None:
        print(f"SKIP evals: {ticket_id} is not in the synced store. Run: uv run python -m app.connector sync --full", file=sys.stderr)
        return 2
    ruling = policy.governing(found.items)
    aside = {s["item"]["id"]: s["winner"]["id"] for s in ruling.set_aside}
    t = found.ticket
    print(f"{ticket_id} ({t['category']}): {t['subject']}")
    for i in found.items:
        status = f"set aside, {aside[i['id']]} governs" if i["id"] in aside else "in use"
        print(f"  {i['id']:<19}{i['authority'] or 'system record':<16}{status:<36}{i['title']}")
        print(f"  {'':<19}{i['detail']}")
    for g in found.gaps:
        print(f"  gap: {g}")
    return 0


def add_label(conn, a) -> int:
    found = items.gather(conn, a.ticket, systems.FETCHED)
    if found.ticket is None:
        print(f"SKIP evals: {a.ticket} is not in the synced store. Run: uv run python -m app.connector sync --full", file=sys.stderr)
        return 2
    path = cs.newest("dev")
    existing = cs.load(path)
    twin = [c.case_id for c in existing if c.ticket_id == a.ticket]
    if twin:
        print(f"SKIP evals: {a.ticket} is already labelled as {twin[0]}", file=sys.stderr)
        return 2
    known = {i["id"] for i in found.items}
    evidence, permit = ids(a.evidence), ids(a.permit)
    unknown = [e for e in evidence if e not in known]
    if unknown:
        print(f"SKIP evals: {', '.join(unknown)} is not evidence of {a.ticket}. See: uv run python -m app.evals evidence {a.ticket}", file=sys.stderr)
        return 2
    case = cs.parse(cs.Case(cs.next_id(existing), found.ticket["category"], a.stratum, a.ticket, tuple(evidence), tuple(permit), a.decision).to_json(), "the label")
    cs.append(path, case)
    print(f"added {case.case_id} to dev {path.parent.name}: {case.ticket_id} ({case.category}, {case.stratum}), expects {case.expected_decision}, "
          f"permits {','.join(case.permitted_actions)}")
    return 0


def both(conn, model, name: str):
    path = cs.newest(name)
    found = cs.load(path)
    return path, found, runner.evaluate(conn, model, found, "baseline"), runner.evaluate(conn, model, found, "candidate")


def show_run(conn, model, name: str) -> int:
    path, found, base, cand = both(conn, model, name)
    print(f"{name} {path.parent.name}: {len(found)} cases, each run under both systems")
    for b, c in zip(base, cand):
        print(f"{b.case.case_id}  {b.case.ticket_id}  {b.case.stratum:<14} expects {b.case.expected_decision}")
        print(f"    baseline   {b.verdict.result:<8} {b.verdict.reason}")
        print(f"    candidate  {c.verdict.result:<8} {c.verdict.reason}")
    tally = lambda rows: ", ".join(f"{sum(1 for r in rows if r.verdict.result == k)} {k}" for k in ("pass", "fail", "abstain"))  # noqa: E731
    print(f"baseline: {tally(base)}")
    print(f"candidate: {tally(cand)}")
    return 0


def show_compare(conn, model, name: str, as_json: bool) -> int:
    path, found, base, cand = both(conn, model, name)
    diff = report.compare(base, cand)
    if as_json:
        print(json.dumps({"set": name, "version": path.parent.name, "cases": len(found),
                          "baseline": report.summarize(base), "candidate": report.summarize(cand),
                          "better": [c for c, _ in diff["better"]], "worse": [c for c, _ in diff["worse"]],
                          "neither": [c for c, _ in diff["neither"]], "tickets": {r.case.case_id: r.case.ticket_id for r in base},
                          "verdicts": {b.case.case_id: {"baseline": b.verdict.result, "candidate": c.verdict.result} for b, c in zip(base, cand)}}))
        return 0
    print(f"{name} {path.parent.name}: {len(found)} cases, the same cases under both systems")
    print()
    for line in table(f"baseline ({SYSTEM_TEXT['baseline']})", base) + [""] + table(f"candidate ({SYSTEM_TEXT['candidate']})", cand):
        print(line)
    by = {r.case.case_id: r for r in cand}
    base_by = {r.case.case_id: r for r in base}
    print()
    for label, key, fmt in (("better with the candidate", "better", lambda i, was: f"{i} {by[i].case.ticket_id} ({was} -> pass)"),
                            ("worse with the candidate", "worse", lambda i, now: f"{i} {by[i].case.ticket_id} (pass -> {now})"),
                            ("no answer from either", "neither", lambda i, _: f"{i} {by[i].case.ticket_id}")):
        print(f"{label}: " + (", ".join(fmt(i, x) for i, x in diff[key]) or "none"))
    for i, _ in diff["worse"]:
        print(f"  {i} under the candidate: {by[i].verdict.reason}; under the baseline: {base_by[i].verdict.reason}")
    return 0


def disagree(name: str) -> int:
    path = Path(name)
    if not path.is_file():
        raise cs.CaseError(f"there is no file {name}")
    mine = {c.case_id: c for c in cs.load(cs.newest("dev"))}
    show = lambda v: ",".join(v) or "-" if isinstance(v, tuple) else v  # noqa: E731
    differing = 0
    for theirs in cs.load(path):
        yours = mine.get(theirs.case_id)
        if yours is None or yours.ticket_id != theirs.ticket_id:
            continue
        diffs = [f for f in ("stratum", "expected_decision", "expected_evidence", "permitted_actions") if getattr(yours, f) != getattr(theirs, f)]
        for f in diffs:
            print(f"{theirs.case_id} {theirs.ticket_id}  {f}: yours {show(getattr(yours, f))}; reviewer {show(getattr(theirs, f))}")
        differing += bool(diffs)
    print(f"{differing} of {len(mine)} cases differ from the reviewer's labels")
    return 0


def promote(a) -> int:
    dev = cs.load(cs.newest("dev"))
    path = runner.regression_path(cs.EVALS_DIR)
    made = runner.promote(dev, runner.load_if_there(path), a.case_ids, a.why)
    runner.save(path, made)
    for c in made:
        print(f"added {c.case_id} to regression {path.parent.name} (from dev {c.from_case}): {c.ticket_id}, expects {c.expected_decision}")
    if not made:
        print("nothing to add: those cases are already in the regression set")
    return 0


def gate(conn, model, system: str) -> int:
    path = runner.regression_path(cs.EVALS_DIR)
    found = runner.load_if_there(path)
    if not found:
        print("SKIP evals-gate: there are no regression cases yet. Copy the failures first: uv run python -m app.evals promote <case id> --why \"...\"")
        return 2
    rows = runner.evaluate(conn, model, found, system)
    for r in rows:
        print(f"{r.verdict.result.upper():<8}{r.case.case_id}  from dev {r.case.from_case}  {r.case.ticket_id}  {r.verdict.reason}")
    bad = [r for r in rows if r.verdict.result != "pass"]
    if bad:
        print(f"FAIL evals-gate: {len(bad)} of {len(rows)} regression cases do not pass ({system})")
        return 1
    print(f"PASS evals-gate: {len(rows)} regression cases pass ({system})")
    return 0


def main(argv: list[str] | None = None) -> int:
    a = build().parse_args(sys.argv[1:] if argv is None else argv)
    try:
        if a.command == "cases":
            return show_cases(a.set)
        if a.command == "promote":
            return promote(a)
        if a.command == "disagree":
            return disagree(a.file)
        cfg = Settings.from_env()
        try:
            conn = ticket_store.connect(cfg.db_dsn)
        except psycopg.OperationalError:
            print("SKIP evals: the database is not reachable on 127.0.0.1:5460. Start it with: make db-up", file=sys.stderr)
            return 2
        with conn:
            if a.command == "evidence":
                return show_evidence(conn, a.ticket)
            if a.command == "label":
                return add_label(conn, a)
            if not model_up(cfg):
                print("SKIP evals: the model endpoint is not running on 127.0.0.1:8613. Start it with: make m12-mocks", file=sys.stderr)
                return 2
            model = ModelClient(cfg.model_base_url, cfg.model_api_key, cfg.model_name, cfg.model_timeout)
            if a.command == "run":
                return show_run(conn, model, a.set)
            if a.command == "compare":
                return show_compare(conn, model, a.set, a.json)
            return gate(conn, model, a.system)
    except cs.CaseError as e:
        print(f"SKIP evals: {e}", file=sys.stderr)
        return 2
    except psycopg.errors.UndefinedTable:
        print("SKIP evals: the tables are missing. Run: make m12-migrate", file=sys.stderr)
        return 2
    except NotImplementedError as e:
        print(f"FAIL evals: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
