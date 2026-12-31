"""Command line for the staged release. Run from labs/fde-lab/:  uv run python -m app.release <command>

  migrate [up|down|check]        create the release tables and put back stage replay (up, the default), remove them (down), or
                                 check that up, down and up again work on a scratch schema (check)
  status                         the stage, who is shown the new version, the generation switch, the latest gate
  gate [--only A,B] [--no-record] run the release gate: package, tests, evaluation, controls (the page must be running)
  stage <replay|shadow|opt_in|general>   move to a stage; moving forward needs a passing gate for this code
  cohort add <user> | list       the opt-in group
  traffic --as <user>            open the ticket pages of the labelled cases as that user and say what they were shown
  peek <ticket id> --as <user>   open one ticket page as that user and say what they were shown
  shadow                         the hidden runs of the new version, compared with the labelled cases
  watch                          read the rollback trigger over the latest runs (exit 1 when it is tripped)
  rollback --reason TEXT         back to replay, generation off; the evidence panel stays
  fingerprint                    the fingerprint of the code that would be released
  golive                         copy the code to a new folder, check the fingerprint there, run the tests and the evaluation there

Exit 0 done, 1 refused or not as required, 2 cannot tell (database, page or model endpoint not running, bad arguments).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import psycopg

from ..actions import audit
from ..ai import switches
from ..ai.adapter import ModelClient
from ..connector import store as ticket_store
from ..evals import cases as cs
from ..evals.report import percentile
from ..identity import PRINCIPALS, actor_named
from ..settings import LAB_DIR, Settings
from . import fingerprint, gate, rules, shadow, state, traffic

DEFAULT_BY = "kenji"
SERVING = {
    "replay": "everyone: the evidence panel only (the new version is not run)",
    "shadow": "everyone: the evidence panel only (the new version answers beside it, hidden)",
    "opt_in": "the opt-in group: the evidence panel and the assist; everyone else: the evidence panel only",
    "general": "everyone: the evidence panel and the assist",
}


class Parser(argparse.ArgumentParser):
    def error(self, message):  # exit 2, like every other bad argument in the kit
        print(f"SKIP release: {message}. See: uv run python -m app.release --help", file=sys.stderr)
        raise SystemExit(2)


def build() -> Parser:
    p = Parser(prog="python -m app.release")
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    sub.add_parser("migrate").add_argument("direction", nargs="?", default="up", choices=("up", "down", "check"))
    sub.add_parser("status")
    g = sub.add_parser("gate")
    g.add_argument("--only", default="")
    g.add_argument("--no-record", action="store_true")
    s = sub.add_parser("stage")
    s.add_argument("name")
    s.add_argument("--by", default=DEFAULT_BY)
    c = sub.add_parser("cohort")
    c.add_argument("action", choices=("add", "list"))
    c.add_argument("user", nargs="?")
    c.add_argument("--by", default=DEFAULT_BY)
    t = sub.add_parser("traffic")
    t.add_argument("--as", dest="user", required=True)
    k = sub.add_parser("peek")
    k.add_argument("ticket")
    k.add_argument("--as", dest="user", required=True)
    sub.add_parser("shadow")
    sub.add_parser("watch")
    r = sub.add_parser("rollback")
    r.add_argument("--reason", required=True)
    r.add_argument("--by", default=DEFAULT_BY)
    sub.add_parser("fingerprint")
    sub.add_parser("golive")
    return p


def model_up(cfg: Settings) -> bool:
    try:
        urllib.request.urlopen(cfg.model_base_url.rsplit("/v1", 1)[0] + "/health", timeout=3).close()
        return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def audit_row(conn, by: str, action: str, target: str, decision: str, reason: str = "") -> None:
    try:
        audit.record(conn, actor_named(by), action, target, decision, reason)
    except psycopg.Error:  # the audit table is part of module 11: without it the release still works
        conn.rollback()


def need_tables(conn) -> state.Control | None:
    ctl = state.control(conn)
    if not ctl.present:
        print("SKIP release: the release tables are missing. Run: make m15-migrate", file=sys.stderr)
        return None
    return ctl


def serving_text(ctl: state.Control, generation_on: bool) -> str:
    text = SERVING[ctl.stage]
    if ctl.stage == "opt_in":
        text = text.replace("the opt-in group", f"the opt-in group ({', '.join(sorted(ctl.cohort)) or 'nobody yet'})")
    return text if generation_on else text + " [the assist is switched off, so nobody is shown it]"


def do_migrate(conn, cfg: Settings, direction: str) -> int:
    if direction == "up":
        state.migrate(conn)
        state.reset(conn)
        print("migrated: app.release_state, app.release_cohort, app.release_runs, app.release_gates (stage replay, nobody in the group)")
        return 0
    if direction == "down":
        state.migrate_down(conn)
        print("removed: the four release tables")
        return 0
    scratch = ticket_store.connect(cfg.db_dsn, schema="pg_temp")
    try:
        for step in state.round_trip(scratch):
            print(f"  {step}")
    except AssertionError as e:
        print(f"FAIL release-migration: {e}")
        return 1
    finally:
        scratch.close()
    print("PASS release-migration: up, down and up again on a scratch schema")
    return 0


def do_status(conn, cfg: Settings) -> int:
    ctl = need_tables(conn)
    if ctl is None:
        return 2
    fp = fingerprint.tree_hash(LAB_DIR)
    now = switches.read(conn, cfg)
    g = state.latest_gate(conn)
    if g is None:
        gate_text = "no gate run yet"
    elif g["passed"] and g["fingerprint"] == fp:
        gate_text = f"passed for this code (fingerprint {fp[:12]})"
    elif g["passed"]:
        gate_text = f"passed for other code (fingerprint {g['fingerprint'][:12]}); the code has changed since, so run the gate again"
    else:
        gate_text = f"failed ({g['detail']})"
    hidden, shown = len(state.recent_runs(conn, 100000, "shadow")), len(state.recent_runs(conn, 100000, "served"))
    print(f"{'stage':<22}{ctl.stage}")
    print(f"{'serving':<22}{serving_text(ctl, now.generation)}")
    print(f"{'generation switch':<22}{'on' if now.generation else 'off'}")
    print(f"{'latest gate':<22}{gate_text}")
    print(f"{'runs stored':<22}{hidden} hidden (shadow), {shown} shown")
    return 0


def do_gate(conn, cfg: Settings, only: str, record: bool) -> int:
    wanted = [n for n in (only.split(",") if only else gate.NAMES) if n]
    unknown = [n for n in wanted if n not in gate.NAMES]
    if unknown:
        print(f"SKIP release-gate: unknown check {', '.join(unknown)}. The checks are: {', '.join(gate.NAMES)}", file=sys.stderr)
        return 2
    fp = fingerprint.tree_hash(LAB_DIR)
    print(f"release gate for fingerprint {fp[:12]}", flush=True)
    results: list[gate.Result] = []
    for name in wanted:
        if name == "package":
            r = gate.check_package(LAB_DIR)
        elif name == "tests":
            r = gate.check_tests(LAB_DIR)
        elif name == "evaluation":
            if model_up(cfg):
                model = ModelClient(cfg.model_base_url, cfg.model_api_key, cfg.model_name, cfg.model_timeout)
                r = gate.check_evaluation(conn, model)
            else:
                r = gate.Result("evaluation", "skip", "the model endpoint is not running on 127.0.0.1:8613. Start it with: make m15-mocks")
        else:
            r = gate.check_controls(LAB_DIR)
        results.append(r)
        print(gate.line(r), flush=True)
    if fingerprint.tree_hash(LAB_DIR) != fp:
        results.append(gate.Result("fingerprint", "fail", "the files changed while the gate ran, so the result is for code that no longer exists"))
        print(gate.line(results[-1]))
    code = gate.verdict(results)
    failed = [r.name for r in results if r.status == "fail"]
    if code == 0:
        detail = f"{len(results)} of {len(results)} checks pass for fingerprint {fp[:12]}"
        print(f"PASS release-gate: {detail}")
    elif code == 1:
        detail = f"{len(failed)} of {len(results)} checks fail ({', '.join(failed)})"
        print(f"FAIL release-gate: {detail}; this is not recorded as a pass")
    else:
        detail = "a check could not run: " + ", ".join(r.name for r in results if r.status == "skip")
        print(f"SKIP release-gate: {detail}")
    if record and state.present(conn):
        state.record_gate(conn, fp, code == 0, detail)
        audit_row(conn, DEFAULT_BY, "run_gate", fp[:12], "allowed" if code == 0 else "failed", "" if code == 0 else ",".join(failed) or "skip")
    return code


def do_stage(conn, cfg: Settings, name: str, by: str) -> int:
    ctl = need_tables(conn)
    if ctl is None:
        return 2
    if by not in PRINCIPALS:
        print(f"SKIP release: {by} is not a known user", file=sys.stderr)
        return 2
    if name == ctl.stage:
        print(f"stage is already {name}")
        return 0
    runs = state.recent_runs(conn, state.WINDOW, "shadow" if name == "opt_in" else "served") if name in ("opt_in", "general") else []
    why = state.advance_refusal(ctl.stage, name, gate_ok=state.gate_ok(conn, fingerprint.tree_hash(LAB_DIR)),
                                generation_on=switches.read(conn, cfg).generation, cohort=ctl.cohort, runs=runs,
                                trigger=rules.rollback_reason(runs))
    if why:
        audit_row(conn, by, "set_stage", name, "denied", "release_gate_required" if "gate" in why else "not_allowed")
        print(f"FAIL release-stage: {why}")
        return 1
    state.set_stage(conn, name, by)
    audit_row(conn, by, "set_stage", name, "allowed")
    print(f"stage is now {name} (was {ctl.stage}). Serving: {SERVING[name]}")
    return 0


def do_cohort(conn, a) -> int:
    ctl = need_tables(conn)
    if ctl is None:
        return 2
    if a.action == "list":
        print(", ".join(sorted(ctl.cohort)) or "nobody is in the opt-in group yet")
        return 0
    if not a.user or a.user not in PRINCIPALS or PRINCIPALS[a.user][2] != "user":
        print(f"SKIP release: {a.user or 'a user name'} is not a person the application knows. Known: {', '.join(k for k, v in PRINCIPALS.items() if v[2] == 'user')}",
              file=sys.stderr)
        return 2
    state.add_cohort(conn, a.user, a.by)
    audit_row(conn, a.by, "add_cohort", a.user, "allowed")
    print(f"added {a.user} to the opt-in group (now: {', '.join(sorted(state.control(conn).cohort))})")
    return 0


def dev_tickets() -> list[str]:
    return [c.ticket_id for c in cs.load(cs.newest("dev"))]


def do_traffic(conn, user: str) -> int:
    if user not in PRINCIPALS:
        print(f"SKIP release: {user} is not a known user", file=sys.stderr)
        return 2
    ctl = need_tables(conn)
    if ctl is None:
        return 2
    tickets = dev_tickets()
    prefix = f"traffic-{uuid.uuid4().hex[:6]}"
    for i, t in enumerate(tickets, 1):
        status, evidence, assist = traffic.shown(t, user, f"{prefix}-{i}")
        if status == 0:
            print("SKIP release: the page is not running on 127.0.0.1:8600. Start it with: make m15-app", file=sys.stderr)
            return 2
        print(f"{t}  {status}  evidence panel: {'shown' if evidence else 'missing'}  assist: {'shown' if assist else 'not shown'}")
    expected = len(tickets) if rules.exposure(ctl.stage, user, ctl.cohort) != "none" else 0
    count = lambda: conn.execute("SELECT count(*) FROM release_runs WHERE correlation_id LIKE %s", (prefix + "-%",)).fetchone()[0]  # noqa: E731
    stored = traffic.wait_for_runs(count, expected)
    print(f"{len(tickets)} pages opened as {user}; {stored} runs stored by the release log (expected {expected})")
    if stored < expected:
        print("FAIL release-traffic: fewer runs were stored than pages that should have run the new version. Is the page started with make m15-app?")
        return 1
    return 0


def do_peek(ticket: str, user: str) -> int:
    if user not in PRINCIPALS:
        print(f"SKIP release: {user} is not a known user", file=sys.stderr)
        return 2
    status, evidence, assist = traffic.shown(ticket, user)
    if status == 0:
        print("SKIP release: the page is not running on 127.0.0.1:8600. Start it with: make m15-app", file=sys.stderr)
        return 2
    print(f"{ticket} as {user}: status {status}, evidence panel {'shown' if evidence else 'missing'}, assist {'shown' if assist else 'not shown'}")
    return 0 if status == 200 else 1


def do_shadow(conn) -> int:
    if need_tables(conn) is None:
        return 2
    rows = state.recent_runs(conn, 100000, "shadow")
    if not rows:
        print("SKIP release: no hidden runs yet. Open some tickets in the shadow stage: uv run python -m app.release traffic --as tomas", file=sys.stderr)
        return 2
    try:
        labelled = cs.load(cs.newest("dev"))
    except cs.CaseError:
        labelled = []
    shown = shadow.lines(rows, labelled)
    s = shadow.summary(rows, shown)
    print(f"shadow runs: {s['runs']} tickets (the newest hidden run of each; no person was shown any of them)")
    print(f"{'ticket':<11} {'current page':<21} {'new version would':<20} {'label':<9} {'grade':<8} {'ms':>5}")
    for l in shown:
        print(f"{l['ticket']:<11} {l['current']:<21} {l['action']:<20} {l['label']:<9} {l['verdict']:<8} {l['elapsed_ms']:>5}")
        if l["verdict"] not in ("pass", "-"):
            print(f"{'':<11} {l['why']}")
    print(f"graded against the labelled cases: {s['pass']} pass, {s['fail']} fail, {s['abstain']} abstain")
    print(f"no answer from the model: {s['no_answer']} of {s['runs']}")
    print(f"p95 time of the assist step: {s['p95_ms']} ms (the rollback trigger is {rules.P95_LIMIT_MS} ms)")
    return 0


def do_watch(conn) -> int:
    if need_tables(conn) is None:
        return 2
    runs = state.recent_runs(conn, state.WINDOW)
    p95 = percentile([r["elapsed_ms"] for r in runs], 95)
    silent = sum(1 for r in runs if r["reason"] == "unavailable")
    print(f"last {len(runs)} runs: p95 {p95} ms (limit {rules.P95_LIMIT_MS}), no answer {silent} of {len(runs)} (limit {round(rules.NO_ANSWER_LIMIT * 100)}%)")
    why = rules.rollback_reason(runs)
    if why:
        print(f"FAIL release-watch: {why}. To go back: uv run python -m app.release rollback --reason \"<what you saw>\"")
        return 1
    if len(runs) < rules.MIN_RUNS:
        print(f"PASS release-watch: {len(runs)} runs are too few to judge (it needs {rules.MIN_RUNS})")
    else:
        print("PASS release-watch: the trigger is not tripped")
    return 0


def do_rollback(conn, cfg: Settings, reason: str, by: str) -> int:
    ctl = need_tables(conn)
    if ctl is None:
        return 2
    if by not in PRINCIPALS:
        print(f"SKIP release: {by} is not a known user", file=sys.stderr)
        return 2
    state.set_stage(conn, "replay", by)
    switches.set_row(conn, "GENERATION_ENABLED", "off", by)
    audit_row(conn, by, "rollback", ctl.stage, "allowed", reason[:200])
    print(f"rolled back: stage {ctl.stage} -> replay")
    print("GENERATION_ENABLED is now off: no ticket page asks the model")
    print("serving now: everyone gets the evidence panel only")
    print(f"reason on record: {reason}")
    return 0


def do_golive() -> int:
    live = fingerprint.tree_hash(LAB_DIR)
    work = Path(tempfile.mkdtemp(prefix="golive-"))
    try:
        for name, path in fingerprint.members(LAB_DIR):
            (work / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, work / name)
        if (LAB_DIR / "app" / ".env").is_file():  # local settings are not part of the fingerprint but the app needs them to start
            shutil.copy2(LAB_DIR / "app" / ".env", work / "app" / ".env")
        copy = fingerprint.tree_hash(work)
        same = copy == live
        print(f"clean copy in a new folder; fingerprint {copy[:12]}, working copy {live[:12]}: {'the same' if same else 'DIFFERENT'}")
        env = {**os.environ, "PYTHONPATH": f"{work}{os.pathsep}{LAB_DIR}", "PYTHONDONTWRITEBYTECODE": "1"}
        p = subprocess.run([sys.executable, "-m", "app.release", "gate", "--only", "tests,evaluation", "--no-record"], cwd=work, env=env,
                           capture_output=True, text=True, timeout=1200)
        print(p.stdout.rstrip())
        if p.stderr.strip():
            print(p.stderr.rstrip(), file=sys.stderr)
        if not same:
            print("FAIL release-golive: the clean copy does not have the fingerprint of the working copy")
            return 1
        if p.returncode == 0:
            print("PASS release-golive: the clean copy has the same fingerprint and passes the tests and the evaluation")
        else:
            print("FAIL release-golive: the clean copy does not pass" if p.returncode == 1 else "SKIP release-golive: a check could not run in the clean copy")
        return p.returncode
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    a = build().parse_args(sys.argv[1:] if argv is None else argv)
    if a.command == "fingerprint":
        print(f"fingerprint {fingerprint.tree_hash(LAB_DIR)}")
        print(f"{len(fingerprint.members(LAB_DIR))} files under app/ and evals/")
        return 0
    if a.command == "golive":
        return do_golive()
    if a.command == "peek":
        return do_peek(a.ticket, a.user)
    cfg = Settings.from_env()
    try:
        conn = ticket_store.connect(cfg.db_dsn)
    except psycopg.OperationalError:
        print("SKIP release: the database is not reachable on 127.0.0.1:5460. Start it with: make db-up", file=sys.stderr)
        return 2
    try:
        with conn:
            if a.command == "migrate":
                return do_migrate(conn, cfg, a.direction)
            if a.command == "status":
                return do_status(conn, cfg)
            if a.command == "gate":
                return do_gate(conn, cfg, a.only, not a.no_record)
            if a.command == "stage":
                return do_stage(conn, cfg, a.name, a.by)
            if a.command == "cohort":
                return do_cohort(conn, a)
            if a.command == "traffic":
                return do_traffic(conn, a.user)
            if a.command == "shadow":
                return do_shadow(conn)
            if a.command == "watch":
                return do_watch(conn)
            return do_rollback(conn, cfg, a.reason, a.by)
    except cs.CaseError as e:
        print(f"SKIP release: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
