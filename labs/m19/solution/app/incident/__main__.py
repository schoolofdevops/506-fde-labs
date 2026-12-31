"""Command line for the incident. Run from labs/fde-lab/:  uv run python -m app.incident <command>

  status                 the system as an operator sees it: the health check, the list read, the oldest saved copy, the generation switch
  inject                 play the incident: the list read starts answering 429, the scheduled sync fails, the saved copies are set back
                         three hours (the lab cannot wait; in production the clock does it), and the seven labelled tickets are opened
  traffic --as <user>    open the seven labelled tickets and say what each page showed
  timeline               the sync runs and the pages in time order, rebuilt from var/traces.jsonl
  affected               the tickets that were shown a draft from a copy older than the limit, listed from var/traces.jsonl
  recover                list reads answer again, run a full sync, confirm the saved copies are current

Everything here talks to the sandbox only. Exit 0 done, 1 not as required (no affected ticket found, not recovered), 2 cannot tell
(the page, the database or the sandbox is not running, bad arguments).
"""
from __future__ import annotations

import argparse
import http.client
import json
import sys
from urllib.parse import urlsplit

import httpx
import psycopg

from ..connector import store as ticket_store
from ..connector.filelog import FileLog
from ..connector.source import SourceUnavailable, TicketSource
from ..connector.sync import run_sync
from ..ai import switches
from ..identity import PRINCIPALS
from ..observe import report, tracing
from ..observe.__main__ import DEV_TICKETS, HOST, PORT, not_running, shown, trace_path, visit, what_was_shown
from ..observe.rules import STALE_AFTER_MINUTES
from ..settings import Settings
from . import age, rules, timeline

SET_BACK_HOURS = 3


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"SKIP incident: {message}. See: uv run python -m app.incident --help", file=sys.stderr)
        raise SystemExit(2)


def build() -> Parser:
    p = Parser(prog="python -m app.incident")
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    for name in ("status", "inject", "timeline", "affected", "recover"):
        sub.add_parser(name)
    sub.add_parser("traffic").add_argument("--as", dest="user", required=True)
    return p


def limit_of(cfg: Settings) -> int:
    return cfg.stale_copy_limit_minutes if cfg.stale_copy_limit_minutes is not None else STALE_AFTER_MINUTES


def throttle(cfg: Settings, on: bool) -> bool:
    """Switch the sandbox's 429 on or off. False when the sandbox cannot be reached."""
    try:
        r = httpx.post(cfg.ticketing_base_url.rstrip("/") + "/_lab/throttle", json={"on": on}, timeout=5.0)
        return r.status_code == 200
    except httpx.HTTPError:
        return False


def list_read_status(cfg: Settings) -> int | None:
    """The status of one list read as the sync would make it, or None when the sandbox does not answer."""
    try:
        return httpx.get(cfg.ticketing_base_url.rstrip("/") + "/tickets", params={"limit": 1}, timeout=5.0,
                         headers={"Authorization": f"Bearer {cfg.ticketing_api_token}"}).status_code
    except httpx.HTTPError:
        return None


def health_answer() -> str | None:
    try:
        c = http.client.HTTPConnection(HOST, PORT, timeout=10)
        c.request("GET", "/health")
        return json.loads(c.getresponse().read().decode("utf-8")).get("status", "?")
    except (OSError, ValueError):
        return None


def database(cfg: Settings):
    try:
        return ticket_store.connect(cfg.db_dsn)
    except psycopg.Error:
        print("SKIP incident: the database is not reachable on 127.0.0.1:5460. Start it with: make db-up", file=sys.stderr)
        return None


def oldest(cfg: Settings) -> int | None:
    conn = database(cfg)
    if conn is None:
        return None
    try:
        return age.oldest_minutes(conn)
    except psycopg.Error:
        return None
    finally:
        conn.close()


def table(rows: list[tuple[str, str]]) -> None:
    print(f"{'check':<28}answer")
    for name, answer in rows:
        print(f"{name:<28}{answer}")


def cmd_status(cfg: Settings) -> int:
    conn = database(cfg)
    if conn is None:
        return 2
    try:
        old, gen = age.oldest_minutes(conn), switches.read(conn, cfg)
    finally:
        conn.close()
    health, listed = health_answer(), list_read_status(cfg)
    table([("page /health", health or "not running"),
           ("ticketing list read", "no answer" if listed is None else f"{listed}" + (" (rate limited)" if listed == 429 else "")),
           ("oldest saved copy", "none synced" if old is None else f"{timeline.count(old, 'minute')} (limit {limit_of(cfg)})"),
           ("generation switch", "on" if gen.generation else "off")])
    return 0 if health else not_running()


def run_traffic(user: str, cfg: Settings) -> int:
    if user not in PRINCIPALS:
        print(f"SKIP incident: {user} is not a known user", file=sys.stderr)
        return 2
    tracing.configure(trace_path(cfg), "browser")
    print(f"{'ticket':<12}{'status':>7}  page showed")
    bad = 0
    for ticket in DEV_TICKETS:
        status, html, _ = visit(user, "GET", f"/tickets/{ticket}", f"incident-{ticket}")
        if status == 0:
            return not_running()
        bad += status != 200
        if 'class="stale-copy"' in html:
            what = "no draft: copy too old"
        elif "Assist is switched off" in html:
            what = "assist switched off"
        else:
            what = what_was_shown(html)
        print(f"{ticket:<12}{status:>7}  {what if status == 200 else '-'}")
    return 0 if not bad else 1


def cmd_inject(cfg: Settings) -> int:
    conn = database(cfg)
    if conn is None:
        return 2
    if not throttle(cfg, True):
        print("SKIP incident: the sandbox ticketing system did not take the switch. Start it with: make m17-mocks", file=sys.stderr)
        return 2
    print("1. ticketing system: every list read now answers 429 with Retry-After: 1 (single-ticket reads still work)")
    tracing.configure(trace_path(cfg), "connector")
    source = TicketSource(cfg, FileLog(cfg.log_file, service="connector"))
    try:
        rep = run_sync(source, conn, FileLog(cfg.log_file, service="connector"))
        print(f"2. scheduled sync {rep['run_id']}: it worked ({rep['source_count']} tickets). The throttle did not stop it.")
    except SourceUnavailable as e:
        conn.rollback()
        print(f"2. scheduled sync: failed after {source.stats.retries + 1} list reads. {e}. Nothing was written.")
    try:
        n = age.set_back(conn, SET_BACK_HOURS)
    finally:
        conn.close()
    print(f"3. {n} saved copies set back {SET_BACK_HOURS} hours: the lab cannot wait, and in production the clock does this")
    print("4. the seven labelled tickets, opened as tomas:")
    return run_traffic("tomas", cfg)


def cmd_traffic(a, cfg: Settings) -> int:
    return run_traffic(a.user, cfg)


def cmd_timeline(cfg: Settings) -> int:
    spans = report.load(trace_path(cfg))
    if not spans:
        print(f"no spans yet in {shown(trace_path(cfg))}: run the sync and open some tickets first", file=sys.stderr)
        return 1
    print(timeline.render(timeline.build(spans, limit_of(cfg)), limit_of(cfg)))
    return 0


def cmd_affected(cfg: Settings) -> int:
    spans = report.load(trace_path(cfg))
    limit = limit_of(cfg)
    ids = rules.affected_tickets(spans, limit)
    if not ids:
        print(f"no ticket was shown a draft from a copy older than {timeline.count(limit, 'minute')} (or the rule that finds them is not written yet)")
        return 1
    drafts = {}
    for s in spans:
        a = s["attrs"]
        if s["name"] == "assist" and a.get("fde.ai.decision") == "draft" and a.get("fde.ticket_id") in ids and a.get("fde.copy_age_minutes", 0) > limit:
            drafts.setdefault(a["fde.ticket_id"], (a.get("fde.category", "-"), a["fde.copy_age_minutes"], s["correlation_id"]))
    print(f"Tickets shown a draft from a copy older than {timeline.count(limit, 'minute')}")
    print(f"{'ticket':<12}{'category':<18}{'copy age (min)':>15}  correlation id")
    for t in ids:
        category, minutes, cid = drafts.get(t, ("-", 0, "-"))
        print(f"{t:<12}{category:<18}{minutes:>15}  {cid}")
    print(f"{len(ids)} ticket{'' if len(ids) == 1 else 's'} affected")
    return 0


def cmd_recover(cfg: Settings) -> int:
    conn = database(cfg)
    if conn is None:
        return 2
    if not throttle(cfg, False):
        print("SKIP incident: the sandbox ticketing system did not take the switch. Start it with: make m17-mocks", file=sys.stderr)
        return 2
    tracing.configure(trace_path(cfg), "connector")
    log = FileLog(cfg.log_file, service="connector")
    try:
        rep = run_sync(TicketSource(cfg, log), conn, log, full=True)
        sync = f"{timeline.count(rep['source_count'], 'ticket')} read, numbers add up: {'yes' if rep['balanced'] else 'NO'}"
    except SourceUnavailable as e:
        conn.rollback()
        sync = f"failed: {e}"
    try:
        old = age.oldest_minutes(conn)
    finally:
        conn.close()
    limit = limit_of(cfg)
    ok = old is not None and old <= limit and sync.endswith("yes")
    table([("ticketing list read", str(list_read_status(cfg))), ("full sync", sync),
           ("oldest saved copy", "none synced" if old is None else f"{timeline.count(old, 'minute')} (limit {limit})"), ("recovered", "yes" if ok else "no")])
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    a = build().parse_args(argv)
    cfg = Settings.from_env()
    if a.command == "status":
        return cmd_status(cfg)
    if a.command == "inject":
        return cmd_inject(cfg)
    if a.command == "traffic":
        return cmd_traffic(a, cfg)
    if a.command == "timeline":
        return cmd_timeline(cfg)
    if a.command == "affected":
        return cmd_affected(cfg)
    return cmd_recover(cfg)


if __name__ == "__main__":
    sys.exit(main())
