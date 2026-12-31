"""Command line for pilot adoption. Run from labs/fde-lab/:  uv run python -m app.adoption <command>

  migrate                          create the table app.session_events (empty)
  load                             replay the recorded observation on the real page: open each ticket as each analyst, press the
                                   buttons the observer saw pressed, store the observer's finer events. The pilot is at stage general.
  session <analyst> <ticket>       one stored session, event by event, and what your rule says about it
  report [--json]                  the application's own counts, the sessions sorted by your rule, the fingerprint of each pattern
  replay [--placement NAME] [--json]  the stored sessions again, with the blocks of the page in another order (default before_note)
  layout                           the order of the blocks on the live page, read as anjali
  who                              who is shown the assist now, and the audit records of the changes to the rollout

Everything here talks to the sandbox only. Exit 0 done, 1 not as required, 2 cannot tell (the page or the database is not running,
nothing loaded yet, bad arguments).
"""
from __future__ import annotations

import argparse
import json
import sys

import psycopg

from ..actions import audit
from ..ai import switches
from ..connector import store as ticket_store
from ..observe import report as span_report
from ..observe import tracing
from ..observe.__main__ import DEV_TICKETS, HOST, PORT, trace_path, visit
from ..release import rules as release_rules
from ..release import state as release_state
from ..settings import Settings
from . import layout, report, rules, store

LAYOUT_TICKET = "TKT-48213"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"SKIP adoption: {message}. See: uv run python -m app.adoption --help", file=sys.stderr)
        raise SystemExit(2)


def build() -> Parser:
    p = Parser(prog="python -m app.adoption")
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    for name in ("migrate", "load", "layout", "who"):
        sub.add_parser(name)
    s = sub.add_parser("session")
    s.add_argument("analyst")
    s.add_argument("ticket")
    sub.add_parser("report").add_argument("--json", action="store_true")
    r = sub.add_parser("replay")
    r.add_argument("--placement", default="before_note")
    r.add_argument("--json", action="store_true")
    return p


def database(cfg: Settings):
    try:
        return ticket_store.connect(cfg.db_dsn)
    except psycopg.Error:
        print("SKIP adoption: the database is not reachable on 127.0.0.1:5460. Start it with: make db-up", file=sys.stderr)
        return None


def not_running() -> int:
    print(f"SKIP adoption: the page is not running on {HOST}:{PORT}. Start it with: make m18-app", file=sys.stderr)
    return 2


def need_sessions(conn) -> list[dict] | None:
    if not store.present(conn):
        print("SKIP adoption: the table app.session_events is missing. Run: make m18-migrate", file=sys.stderr)
        return None
    found = store.sessions(conn)
    if not found:
        print("SKIP adoption: no sessions are loaded yet. Run: uv run python -m app.adoption load", file=sys.stderr)
        return None
    return found


def button_of(events: list[dict]) -> str | None:
    """The button the observer saw pressed on the draft: accepted, edited or rejected, or None."""
    for e in events:
        if e["event"] == "draft_discarded":
            return "rejected"
        if e["event"] == "draft_used":
            return "accepted" if e["edit_pct"] == 0 else "edited"
    return None


def cmd_migrate(cfg: Settings) -> int:
    conn = database(cfg)
    if conn is None:
        return 2
    try:
        store.migrate(conn)
        store.clear(conn)
    finally:
        conn.close()
    print("migrated: app.session_events (empty)")
    return 0


def cmd_load(cfg: Settings) -> int:
    conn = database(cfg)
    if conn is None:
        return 2
    try:
        if not store.present(conn) or not release_state.present(conn):
            print("SKIP adoption: a table is missing. Run: make m18-migrate", file=sys.stderr)
            return 2
        if store.sessions(conn):
            print("SKIP adoption: the observation is already loaded. Start again with: make m18-migrate", file=sys.stderr)
            return 1
        obs = store.observation()
        print(f"loading the recorded observation: {len(obs['analysts'])} analysts, the same {len(obs['queue'])} tickets each")
        release_state.reset(conn)
        release_state.set_stage(conn, "general", "kenji")
        print("pilot stage set to general: every analyst is shown the assist (the pilot as it is in the field)")
        tracing.configure(trace_path(cfg), "browser")
        counts = {a: {"pages": 0, "offered": 0, "buttons": 0} for a in obs["analysts"]}
        differ: list[str] = []
        for s in obs["sessions"]:
            analyst, ticket, cid = s["analyst"], s["ticket"], f"adopt-{s['analyst']}-{s['ticket']}"
            status, html, _ = visit(analyst, "GET", f"/tickets/{ticket}", cid)
            if status == 0:
                return not_running()
            if status != 200:
                print(f"FAIL adoption-load: {ticket} as {analyst} answered {status}")
                return 1
            counts[analyst]["pages"] += 1
            drafted = 'id="draft"' in html
            counts[analyst]["offered"] += drafted
            if ("draft" if drafted else "none") != s["assist"]:
                differ.append(f"{ticket} as {analyst}: the observer saw {s['assist']}, the page showed {'a draft' if drafted else 'no draft'}")
            button = button_of(s["events"])
            if button and drafted:
                status, _, _ = visit(analyst, "POST", f"/tickets/{ticket}/draft", cid + "-button", body=f"outcome={button}")
                if status != 303:
                    print(f"FAIL adoption-load: the button {button} on {ticket} as {analyst} answered {status}")
                    return 1
                counts[analyst]["buttons"] += 1
            events = [dict(e) for e in s["events"]]
            events[0]["draft_offered"] = drafted
            store.save(conn, analyst, ticket, events)
        stored = len(store.sessions(conn))
    finally:
        conn.close()
    print(f"{'analyst':<10}{'pages opened':>14}{'drafts offered':>16}{'buttons pressed':>17}")
    for a, c in counts.items():
        print(f"{a:<10}{c['pages']:>14}{c['offered']:>16}{c['buttons']:>17}")
    print(f"page and observer agree on every ticket: {'no' if differ else 'yes'}")
    for d in differ:
        print(f"  {d}")
    print(f"stored {stored} sessions in app.session_events")
    return 1 if differ else 0


def cmd_session(a, cfg: Settings) -> int:
    conn = database(cfg)
    if conn is None:
        return 2
    try:
        found = need_sessions(conn)
    finally:
        conn.close()
    if found is None:
        return 2
    for s in found:
        if s["analyst"] == a.analyst and s["ticket"] == a.ticket:
            print(report.render_session(a.analyst, a.ticket, s["events"], rules.classify(s["events"])))
            return 0
    print(f"no stored session for {a.analyst} on {a.ticket}. The analysts are {', '.join(sorted({s['analyst'] for s in found}))}; "
          f"the tickets are {', '.join(DEV_TICKETS)}", file=sys.stderr)
    return 1


def counts_of(conn, analysts: list[str]) -> dict[tuple[str, str], int]:
    rows = conn.execute("SELECT actor, event, count(*) FROM usage_events WHERE actor = ANY(%s) GROUP BY actor, event", (analysts,)).fetchall()
    return {(a, e): n for a, e, n in rows}


def one(conn, sql: str, analysts: list[str]) -> int:
    return conn.execute(sql, (analysts,)).fetchone()[0]


def cmd_report(a, cfg: Settings) -> int:
    conn = database(cfg)
    if conn is None:
        return 2
    try:
        found = need_sessions(conn)
        if found is None:
            return 2
        analysts = list(dict.fromkeys(s["analyst"] for s in found))
        usage = report.usage_by_analyst(counts_of(conn, analysts), analysts)
        reads = one(conn, "SELECT count(*) FROM audit_log WHERE action = 'read_ticket' AND actor = ANY(%s)", analysts)
        served = one(conn, "SELECT count(*) FROM release_runs WHERE mode = 'served' AND actor = ANY(%s)", analysts)
        ctl = release_state.control(conn)
    finally:
        conn.close()
    spans = [s for s in span_report.load(trace_path(cfg)) if s["boundary"] == "api" and s["name"] == "assist" and s["correlation_id"].startswith("adopt-")]
    no_draft = sum(1 for s in spans if s["attrs"].get("fde.ai.decision") != "draft")
    built = report.build(found, rules.classify)
    if a.json:
        doc = {"sessions": built["sessions"], "eligible": built["eligible"], "patterns": built["patterns"], "fingerprints": built["fingerprints"],
               "usage": report.usage_total(usage), "audit_reads": reads, "assist_runs": len(spans), "no_draft": no_draft}
        print(json.dumps(doc, sort_keys=True))
        return 0
    total = report.usage_total(usage)
    print("What the application recorded (usage events, one row per analyst)")
    print(report.render_usage(usage))
    print(f"accepted drafts, as the application counts them (used as is or with edits): {total['used_as_is'] + total['used_with_edits']} of {built['eligible']} eligible cases")
    print(f"from the audit records: {reads} ticket reads by these analysts. From the release log: {served} assist runs shown. "
          f"From the spans: {no_draft} of {len(spans)} assist runs gave no draft. Stage: {ctl.stage}.")
    print()
    print("What the sessions show (every session sorted by your rule)")
    print(report.render_patterns(built))
    print()
    print(f"What each pattern looks like in the data (the {built['eligible']} sessions where a draft was offered)")
    print(report.render_fingerprints(built))
    return 0


def cmd_replay(a, cfg: Settings) -> int:
    if a.placement not in layout.ORDERS:
        print(f"SKIP adoption: placement is one of {', '.join(layout.ORDERS)}", file=sys.stderr)
        return 2
    conn = database(cfg)
    if conn is None:
        return 2
    try:
        found = need_sessions(conn)
    finally:
        conn.close()
    if found is None:
        return 2
    result = report.replay(found, rules.classify, a.placement)
    if a.json:
        print(json.dumps(result, sort_keys=True))
        return 0
    print(f"Replay: the recorded sessions again, with the blocks of the page in the order {a.placement}")
    print("blocks, top to bottom: " + ", ".join(layout.order(a.placement)))
    print(report.render_replay(result))
    print("The replay assumes the blocks are about the same height, that someone who reaches the note box has passed the block above it,")
    print("and that a block in view is not a block opened. It shows where the assist would be. It does not show that anyone would open it,")
    print("trust it or send it: that is a prediction, and only a week with the change in front of real analysts can confirm it.")
    return 0


def cmd_layout(cfg: Settings) -> int:
    status, html, _ = visit("anjali", "GET", f"/tickets/{LAYOUT_TICKET}", "adopt-layout")
    if status == 0:
        return not_running()
    if status != 200:
        print(f"FAIL adoption-layout: {LAYOUT_TICKET} as anjali answered {status}")
        return 1
    blocks = layout.live_blocks(html)
    names = {"ticket": "ticket header and history", "evidence": "evidence panel", "note": "note box", "assist": "assist"}
    print(f"the live page, {LAYOUT_TICKET} read as anjali")
    print(f"{'position':<10}block")
    for i, b in enumerate(blocks, 1):
        print(f"{i:<10}{names[b]}")
    if "assist" not in blocks:
        print("the assist is not shown to anjali at this stage")
        return 1
    where = "before" if blocks.index("assist") < blocks.index("note") else "after"
    print(f"the assist is block {blocks.index('assist') + 1} of {len(blocks)}, {where} the note box")
    return 0


def cmd_who(cfg: Settings) -> int:
    conn = database(cfg)
    if conn is None:
        return 2
    try:
        if not release_state.present(conn):
            print("SKIP adoption: the release tables are missing. Run: make m18-migrate", file=sys.stderr)
            return 2
        ctl = release_state.control(conn)
        gen = switches.read(conn, cfg).generation
        changes = [r for r in audit.rows(conn) if r["action"] in ("set_stage", "add_cohort")]
    finally:
        conn.close()
    print(f"stage: {ctl.stage}; opt-in group: {', '.join(sorted(ctl.cohort)) or 'nobody yet'}"
          + ("" if gen else "; the assist is switched off, so nobody is shown it"))
    print(f"{'analyst':<10}sees the assist")
    for who in ("tomas", "meera", "joel"):
        print(f"{who:<10}{'yes' if gen and release_rules.exposure(ctl.stage, who, ctl.cohort) == 'show' else 'no'}")
    print("changes to the rollout, from the audit records")
    print(f"{'audit id':<10}{'by':<8}{'what':<12}{'value':<9}decision")
    for r in changes:
        print(f"{r['audit_id']:<10}{r['actor']:<8}{r['action']:<12}{r['target']:<9}{r['decision']}")
    if not changes:
        print("(none yet)")
    return 0


def main(argv: list[str] | None = None) -> int:
    a = build().parse_args(argv)
    cfg = Settings.from_env()
    return {"migrate": lambda: cmd_migrate(cfg), "load": lambda: cmd_load(cfg), "session": lambda: cmd_session(a, cfg),
            "report": lambda: cmd_report(a, cfg), "replay": lambda: cmd_replay(a, cfg), "layout": lambda: cmd_layout(cfg),
            "who": lambda: cmd_who(cfg)}[a.command]()


if __name__ == "__main__":
    sys.exit(main())
