"""Command line for the independent engagement. Run from labs/fde-lab/:  uv run python -m app.practical <command>

  pack                 what customer pack three holds, and what the practice ERP says to an attempt to buy
  facts                which facts about the buyer your interview has found so far
  init                 write deliverables/purchasing/profiles/erp.toml (a starter to fill in)
  profile erp          print the settings of the profile and say which are blank or wrong
  run erp              read the ERP with the reader of module 22 and print the counts
  limits               which fields of an ERP record do not reach the canonical record: where reuse stops
  baseline             today's figure for each measure the ERP data can show
  accept               is deliverables/purchasing/acceptance-test.md specific enough to agree on?
  plan                 is deliverables/purchasing/plan-12h.md complete?
  brief                (optional) the twelve-hour practical: the five blocks and what needs a correction
  score                (optional) deliverables/purchasing/self-assessment.md against the scoring checklist

Everything here talks to the practice ERP only, and the ERP never takes a purchase. Exit 0 done, 1 not as required, 2 cannot tell (a file is
missing, the ERP is not running, bad arguments).
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import httpx

from ..connector.source import SourceUnavailable
from ..metrics.report import table
from ..reuse import profile, reader
from . import accept, data, measures, plan, score

TEMPLATE = Path(__file__).with_name("erp.template.toml")
START_ERP = "Start the practice ERP in another terminal: make m23-mocks"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"SKIP practical: {message}. See: uv run python -m app.practical --help", file=sys.stderr)
        raise SystemExit(2)


def build() -> Parser:
    p = Parser(prog="python -m app.practical")
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    for name in ("pack", "facts", "init", "limits", "baseline", "accept", "plan", "brief", "score"):
        sub.add_parser(name)
    for name in ("profile", "run"):
        sub.add_parser(name).add_argument("name", choices=["erp"])
    return p


def skip(message: str) -> int:
    print(f"SKIP practical: {message}", file=sys.stderr)
    return 2


def erp_down(e: Exception) -> int:
    return skip(f"{e}. {START_ERP}")


def cmd_pack(a) -> int:
    sheet = data.PACK / "fixtures" / "suppliers.csv"
    try:
        with sheet.open(encoding="utf-8", newline="") as f:
            parts = list(csv.DictReader(f))
        items, _ = data.fetch_all("/items")
        counts, count_pages = data.fetch_all("/inventory-snapshots")
        orders, order_pages = data.fetch_all("/purchase-orders")
        refused = data.status_of("POST", "/purchase-orders")
        today = data.as_of_date()
    except FileNotFoundError:
        return skip(f"{sheet.as_posix()} is not there: is this the labs repository?")
    except data.ErpDown as e:
        return erp_down(e)
    late = measures.late_open_orders(orders, today)
    suppliers = len({r["supplier"] for r in parts})
    print("Marlow Pumps (synthetic): what customer pack three holds")
    print(table(["what", "how many", "where"], [
        ["supplier sheet", f"{len(parts)} parts, {suppliers} suppliers", sheet.as_posix()],
        ["ERP parts", str(len(items)), "GET /items, counted in each"],
        ["ERP warehouse counts", f"{len(counts)} in {count_pages} pages", "GET /inventory-snapshots, one per part per day"],
        ["ERP purchase-order records", f"{len(orders)} in {order_pages} pages", "GET /purchase-orders, " + f"{len({o['po_id'] for o in orders})} distinct orders"],
        ["orders open past their promised date", str(len(late)), "counted from the last copy of each order"],
    ]))
    print(f"An attempt to buy through the ERP (POST /purchase-orders) is answered {refused}: the practice ERP is read-only.")
    print("PASS practical-pack")
    return 0


def cmd_facts(a) -> int:
    from fieldkit import interview, packs
    try:
        found = interview.revealed_so_far("purchasing")
        card = packs.load_person("purchasing", "imran")
    except Exception as e:  # noqa: BLE001  (a missing pack file is the only thing that can go wrong here)
        return skip(str(e))
    facts = card["facts"]
    mine = [f for f in facts if f["id"] in found]
    if not mine:
        print("FAIL practical-facts: no fact about Imran found yet. Ask him one question about one thing: uv run fde ask purchasing imran \"...\"")
        return 1
    print(table(["fact", "topic"], [[f["id"], f["topic"]] for f in mine]))
    print(f"{len(mine)} of {len(facts)} facts about Imran's work found; the rest are still to ask about (or read the transcript: uv run fde transcript purchasing first-meeting)")
    print("PASS practical-facts")
    return 0


def path_of(name: str) -> Path:
    return data.PROFILE_FILE.with_name(f"{name}.toml")


def cmd_init(a) -> int:
    f = path_of("erp")
    f.parent.mkdir(parents=True, exist_ok=True)
    if f.exists():
        print(f"kept {f.as_posix()} (it already exists)")
    else:
        f.write_text(TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"created {f.as_posix()} (16 blank settings to fill in)")
    return 0


def cmd_profile(a) -> int:
    f = path_of(a.name)
    try:
        d = profile.read_dict(f)
    except profile.ProfileError as e:
        return skip(str(e))
    print(table(["setting", "value", "check"], [[s, v if len(v) <= 40 else v[:37] + "...", c] for s, v, c in profile.rows(d)]))
    if profile.problems(d):
        print(f"FAIL practical-profile: {a.name} has {profile.summary(d)}")
        return 1
    print(f"PASS practical-profile: {a.name}: {len(profile.NAMES)} settings, all filled in and consistent")
    return 0


def finished(name: str):
    f = path_of(name)
    try:
        d = profile.read_dict(f)
        if profile.problems(d):
            return None, f"the profile {name} has {profile.summary(d)}. Fix it: uv run python -m app.practical profile {name}"
        return profile.from_dict(d, name), ""
    except profile.ProfileError as e:
        return None, str(e)


def cmd_run(a) -> int:
    p, why = finished(a.name)
    if p is None:
        return skip(why)
    log = Path("var") / "practical.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = reader.run(p, data.base_url(), data.token(), log_path=log)
    except (SourceUnavailable, httpx.HTTPError) as e:
        return skip(f"{a.name} could not be read from {data.base_url()} ({e}). {START_ERP}")
    reasons = ", ".join(f"{k} {v}" for k, v in r.by_reason.items()) or "none"
    print(f"Read {a.name} with {path_of(a.name).as_posix()} (the reader and the retry code of module 22, unchanged)")
    print(f"  source_count   {r.source_count:>5}   records the source sent")
    print(f"  mapped         {len(r.mapped):>5}   as the canonical record: id, title, status, kind, account, created_at, modified_at")
    print(f"  repeats        {r.repeats:>5}   same id, same time, same content: counted once")
    print(f"  held           {len(r.held):>5}   by reason: {reasons}")
    print(f"  pages {r.pages}, retries {r.retries}")
    if r.mapped:
        m = r.mapped[0]
        print(f"  first record   {m['id']}  {m['status']}  modified {m['modified_at']}")
    print(f"  numbers add up: {'yes' if r.balanced else 'NO'}")
    return 0 if r.balanced else 1


def cmd_limits(a) -> int:
    p, why = finished("erp")
    if p is None:
        return skip(why)
    try:
        orders, _ = data.fetch_all(p.list_path)
    except data.ErpDown as e:
        return erp_down(e)
    used = {"id": p.id_field, "title": p.title_field, "status": p.status_field, "modified_at": p.time_field, "created_at": p.created_field,
            "kind": p.kind_field, "account": p.account_field}
    rows = measures.field_carry(orders, used)
    print(table(["field of an ERP record", "becomes", "different values"], [[f, c, str(n)] for f, c, n in rows]))
    lost = [f for f, c, _ in rows if c == "-"]
    print(f"Reuse stops here: {len(lost)} of {len(rows)} fields of an ERP record do not reach the canonical record: {', '.join(lost)}")
    print(f"PASS practical-limits: counted on {len(orders)} records")
    return 0


def read_baselines():
    snapshots, s_pages = data.fetch_all("/inventory-snapshots")
    orders, o_pages = data.fetch_all("/purchase-orders")
    return snapshots, s_pages, orders, o_pages


def cmd_baseline(a) -> int:
    try:
        snapshots, s_pages, orders, o_pages = read_baselines()
    except data.ErpDown as e:
        return erp_down(e)
    print(f"Read the ERP (read-only): {len(snapshots)} warehouse counts in {s_pages} pages, {len(orders)} purchase-order records in {o_pages} pages")
    print(table(["measure", "baseline", "how it is counted"], [[n, str(v), how] for n, v, how in measures.baselines(snapshots, orders)]))
    print("PASS practical-baseline")
    return 0


def read_text(name: str, make: str):
    f = data.DELIVERABLES / name
    if not f.is_file():
        return None, f"{f.as_posix()} is not there: create it with: {make}"
    return f.read_text(encoding="utf-8"), ""


def cmd_accept(a) -> int:
    text, why = read_text("acceptance-test.md", "uv run fde doc new acceptance-test purchasing")
    if text is None:
        return skip(why)
    try:
        snapshots, _, orders, _ = read_baselines()
    except data.ErpDown as e:
        return erp_down(e)
    base = {n: v for n, v, _ in measures.baselines(snapshots, orders)}
    results = accept.evaluate(text, base, data.rules())
    print(table(["rule", "result", "why"], [[r.id, "ok" if r.ok else "not met", r.why] for r in results]))
    failed = [r for r in results if not r.ok]
    if failed:
        print(f"FAIL practical-accept: {len(failed)} of {len(results)} rules not met")
        return 1
    print(f"PASS practical-accept: {len(results)} of {len(results)} rules met")
    return 0


def cmd_plan(a) -> int:
    text, why = read_text("plan-12h.md", "uv run fde doc new plan-12h purchasing")
    if text is None:
        return skip(why)
    rows, results = plan.evaluate(text, data.rules())
    print(table(["hours", "planned", "task"], [[r["hours"], str(r["planned"]), r["task"] if len(r["task"]) <= 60 else r["task"][:57] + "..."] for r in rows]))
    print(table(["rule", "result", "why"], [[r.id, "ok" if r.ok else "not met", r.why] for r in results]))
    failed = [r for r in results if not r.ok]
    if failed:
        print(f"FAIL practical-plan: {len(failed)} of {len(results)} rules not met")
        return 1
    print(f"PASS practical-plan: {len(rows)} blocks, " + " + ".join(str(r["planned"]) for r in rows) + f" = {sum(r['planned'] for r in rows)} hours")
    return 0


def cmd_brief(a) -> int:
    rules = data.rules()["plan"]
    s = data.scoring()
    print(f"The twelve-hour independent practical: Marlow Pumps, {rules['hours']} hours in {rules['blocks']} blocks")
    print(table(["hours", "what the engagement does"], [
        ["1-2", "interview the buyer, choose a decision, agree the acceptance test (you did this in the lab)"],
        ["3-6", "reconcile the records, build a useful baseline, give a first demo, name one reused component"],
        ["7-9", "a changed supplier feed and a limit on sending data outside: adapt, evaluate, write down what is unsafe or unknown"],
        ["10-11", "deploy to the sandbox, show recovery, hand a routine task to the buyer"],
        ["12", "defend the recommendation to a sponsor, an engineer and a product manager; say what another week would change"]]))
    print("No solution is shipped. No real purchase happens: the practice ERP is read-only.")
    print(f"Scored out of {sum(c['points'] for c in s['competencies'])}; the proposed pass mark is {s['pass_mark']}. These need correction and a new assessment:")
    for q in s["corrections"]:
        print(f"  {q}")
    print("PASS practical-brief")
    return 0


def cmd_score(a) -> int:
    text, why = read_text("self-assessment.md", "uv run fde doc new self-assessment purchasing")
    if text is None:
        return skip(why)
    r = score.evaluate(text, data.scoring())
    print(table(["competency", "points", "of", "evidence"], [[x["name"], str(x["points"]), str(x["max"]), x["evidence"] if len(x["evidence"]) <= 50 else x["evidence"][:47] + "..."] for x in r.rows]))
    if r.problems:
        for p in r.problems:
            print(f"  not accepted: {p}")
        print(f"FAIL practical-score: {len(r.problems)} problem{'s' if len(r.problems) != 1 else ''} in the self-assessment")
        return 1
    mark = data.scoring()["pass_mark"]
    print(f"Total {r.total} of {r.maximum}; the proposed pass mark is {mark}: {'met' if r.met else 'not met'}")
    print(f"PASS practical-score: the self-assessment is complete and consistent ({r.total} of {r.maximum})")
    return 0


def main(argv: list[str] | None = None) -> int:
    a = build().parse_args(argv)
    return {"pack": cmd_pack, "facts": cmd_facts, "init": cmd_init, "profile": cmd_profile, "run": cmd_run, "limits": cmd_limits,
            "baseline": cmd_baseline, "accept": cmd_accept, "plan": cmd_plan, "brief": cmd_brief, "score": cmd_score}[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
