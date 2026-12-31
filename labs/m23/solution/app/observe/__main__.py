"""Command line for tracing and measures. Run from labs/fde-lab/:  uv run python -m app.observe <command>

  request <ticket> --as <user> [--id ID] [--no-traceparent]   open one ticket page as a browser would: send a correlation ID (and a
                                                traceparent), print what came back
  traces                                        the latest correlation IDs in the trace file, one row each
  trace <correlation id>                        every span with that ID as a tree, with its boundary and its time
  seen <correlation id>                         the lines with that ID in the page's log, the ticketing system's log and the model's log
  check                                         the privacy check: no key, no header value, no ticket text in a span or a log
  traffic --as <user>                           open the seven labelled tickets and say what each page showed
  outcome <ticket> <accepted|edited|rejected> --as <user>   record what the analyst did with the draft
  report [--hours-later N] [--by category] [--json]         the measures, and where the time went
  alert [--hours-later N]                       the alert rule over the measures (exit 1 when there is something to decide)
  metrics                                       the same facts as OpenTelemetry metric instruments, from the running page
  reset                                         empty the trace file

Exit 0 done, 1 not as required (a check failed, an alert fired, no spans with that ID), 2 cannot tell (the page or database is not
running, bad arguments).
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import sys
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg

from ..connector import store as ticket_store
from ..identity import PRINCIPALS, TENANT_HEADER, USER_HEADER
from ..settings import LAB_DIR, Settings
from . import privacy, report, rules, tracing

HOST, PORT = "127.0.0.1", int(os.environ.get("PROBE_PORT", "8600"))
DEV_TICKETS = ("TKT-48213", "TKT-44047", "TKT-44021", "TKT-44010", "TKT-44026", "TKT-48590", "TKT-44005")  # the labelled dev set of module 12
OUTCOMES = ("accepted", "edited", "rejected")


class Parser(argparse.ArgumentParser):
    def error(self, message):  # exit 2, like every other bad argument in the kit
        print(f"SKIP observe: {message}. See: uv run python -m app.observe --help", file=sys.stderr)
        raise SystemExit(2)


def build() -> Parser:
    p = Parser(prog="python -m app.observe")
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    r = sub.add_parser("request")
    r.add_argument("ticket")
    r.add_argument("--as", dest="user", required=True)
    r.add_argument("--id", default="")
    r.add_argument("--no-traceparent", action="store_true")
    sub.add_parser("traces")
    sub.add_parser("trace").add_argument("correlation_id")
    sub.add_parser("seen").add_argument("correlation_id")
    sub.add_parser("check")
    t = sub.add_parser("traffic")
    t.add_argument("--as", dest="user", required=True)
    o = sub.add_parser("outcome")
    o.add_argument("ticket")
    o.add_argument("outcome", choices=OUTCOMES)
    o.add_argument("--as", dest="user", required=True)
    rp = sub.add_parser("report")
    rp.add_argument("--hours-later", type=int, default=0)
    rp.add_argument("--by", choices=("category",))
    rp.add_argument("--json", action="store_true")
    al = sub.add_parser("alert")
    al.add_argument("--hours-later", type=int, default=0)
    sub.add_parser("metrics")
    sub.add_parser("reset")
    return p


def trace_path(cfg: Settings) -> Path:
    return cfg.trace_file or LAB_DIR / "var" / "traces.jsonl"


def shown(path: Path) -> str:
    try:
        return path.relative_to(LAB_DIR).as_posix()
    except ValueError:
        return str(path)


def visit(user: str, method: str, path: str, correlation_id: str, traceparent: bool = True, body: str | None = None) -> tuple[int, str, str]:
    """One request as a browser: status, body and the correlation id the page sent back. Status 0 when the page is not running.

    The call is a span of its own (boundary browser); with traceparent the page's spans become its children, without it they start
    a new trace and only the correlation id joins them.
    """
    token = tracing.bind(correlation_id)
    try:
        with tracing.span(f"{method} {tracing.template(path, '{ticket_id}')}", "browser", "client",
                          {"http.request.method": method, "url.template": tracing.template(path, "{ticket_id}"), "enduser.id": user}):
            headers = {USER_HEADER: user, TENANT_HEADER: PRINCIPALS[user][0], "X-Correlation-ID": correlation_id}
            if body is not None:
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            if traceparent:
                tracing.inject_headers(headers)
            try:
                c = http.client.HTTPConnection(HOST, PORT, timeout=60)
                c.request(method, path, body=body, headers=headers)
                r = c.getresponse()
                text, echoed, status = r.read().decode("utf-8", "replace"), r.getheader("X-Correlation-ID") or "", r.status
            except OSError:
                tracing.fail()
                return 0, "", ""
            tracing.annotate({"http.response.status_code": status})
            if status >= 500:
                tracing.fail()
            return status, text, echoed
    finally:
        tracing.unbind(token)


def what_was_shown(html: str) -> str:
    if 'id="draft"' in html:
        return "draft offered"
    if 'class="route"' in html:
        return "sent to a person"
    if 'class="no-model"' in html:
        return "no model answer"
    return "no assist" if 'id="assist"' not in html else "assist, no draft"


def not_running(what: str = "the page") -> int:
    print(f"SKIP observe: {what} is not running on {HOST}:{PORT}. Start it with: make m16-app", file=sys.stderr)
    return 2


def cmd_request(a, cfg: Settings) -> int:
    if a.user not in PRINCIPALS:
        print(f"SKIP observe: {a.user} is not a known user", file=sys.stderr)
        return 2
    tracing.configure(trace_path(cfg), "browser")
    cid = a.id or uuid.uuid4().hex[:12]
    status, html, echoed = visit(a.user, "GET", f"/tickets/{a.ticket}", cid, traceparent=not a.no_traceparent)
    if status == 0:
        return not_running()
    print(f"GET /tickets/{a.ticket} as {a.user} -> {status}")
    print(f"  correlation id sent      {cid}")
    print(f"  correlation id returned  {echoed or '(none)'}")
    print(f"  traceparent sent         {'no' if a.no_traceparent else 'yes'}")
    print(f"  evidence panel           {'shown' if '<h2>Evidence</h2>' in html else 'not shown'}")
    print(f"  assist                   {what_was_shown(html)}")
    return 0 if status == 200 and echoed == cid else 1


def cmd_traces(cfg: Settings) -> int:
    spans = report.load(trace_path(cfg))
    if not spans:
        print(f"no spans yet in {shown(trace_path(cfg))}: send a request first (python -m app.observe request ...)", file=sys.stderr)
        return 1
    print(report.render_traces(spans))
    return 0


def cmd_trace(a, cfg: Settings) -> int:
    spans = report.for_correlation(report.load(trace_path(cfg)), a.correlation_id)
    if not spans:
        print(f"no span carries the correlation id {a.correlation_id}. List the ids there are with: python -m app.observe traces", file=sys.stderr)
        return 1
    print(report.render_trace(a.correlation_id, spans))
    return 0


def log_paths(cfg: Settings) -> dict[str, Path]:
    return {"page": cfg.log_file,
            "ticketing system": Path(os.environ.get("TICKETING_LOG_FILE") or LAB_DIR / "var" / "ticketing.log"),
            "model endpoint": Path(os.environ.get("MODEL_LOG_FILE") or LAB_DIR / "var" / "model.log")}


def log_lines(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def cmd_seen(a, cfg: Settings) -> int:
    print(f"{'log':<18}{'lines':>6}  events")
    found = 0
    for name, path in log_paths(cfg).items():
        mine = [r for r in log_lines(path) if r.get("correlation_id") == a.correlation_id]
        found += len(mine)
        events = ", ".join(f"{e} x{n}" for e, n in Counter(r.get("event", "?") for r in mine).items()) or "-"
        print(f"{name:<18}{len(mine):>6}  {events}")
    return 0 if found else 1


def synced_times(cfg: Settings) -> list[datetime] | None:
    try:
        conn = ticket_store.connect(cfg.db_dsn)
    except psycopg.Error:
        return None
    try:
        return [r[0] for r in conn.execute("SELECT synced_at FROM synced_tickets")]
    except psycopg.Error:
        return None
    finally:
        conn.close()


def current_measures(cfg: Settings, hours_later: int) -> tuple[list[dict], dict]:
    spans = report.load(trace_path(cfg))
    times = synced_times(cfg)
    stale = synced = None
    if times is not None:
        now = datetime.now(timezone.utc) + timedelta(hours=hours_later)
        synced, stale = len(times), sum(1 for t in times if rules.freshness(t, now) == "stale")
    return spans, report.measures(spans, stale, synced)


def cmd_check(cfg: Settings) -> int:
    path = trace_path(cfg)
    span_text = path.read_text(encoding="utf-8") if path.is_file() else ""
    logs = {name: p.read_text(encoding="utf-8", errors="replace") for name, p in log_paths(cfg).items() if p.is_file()}
    secrets = {"the ticketing token": cfg.ticketing_api_token, "the model key": cfg.model_api_key}
    texts: list[str] = []
    try:
        conn = ticket_store.connect(cfg.db_dsn)
        try:
            texts = [r[0] for r in conn.execute("SELECT subject FROM synced_tickets")]
        finally:
            conn.close()
    except psycopg.Error:
        print("SKIP observe-privacy: the database is not reachable, so the ticket text could not be checked", file=sys.stderr)
        return 2
    if not span_text.strip():
        print("SKIP observe-privacy: the trace file is empty: send a request first", file=sys.stderr)
        return 2
    problems = privacy.scan(span_text, logs, secrets, texts)
    for p in problems:
        print(f"FAIL {p}")
    if problems:
        print(f"FAIL observe-privacy: {len(problems)} problem{'' if len(problems) == 1 else 's'}")
        return 1
    n = len(span_text.splitlines())
    print(f"PASS observe-privacy: {n} spans and {sum(len(t.splitlines()) for t in logs.values())} log lines scanned; "
          f"no key, no header value and no ticket text ({len(texts)} subjects) found")
    return 0


def cmd_traffic(a, cfg: Settings) -> int:
    if a.user not in PRINCIPALS:
        print(f"SKIP observe: {a.user} is not a known user", file=sys.stderr)
        return 2
    tracing.configure(trace_path(cfg), "browser")
    print(f"{'ticket':<12}{'status':>7}  page showed")
    bad = 0
    for ticket in DEV_TICKETS:
        status, html, _ = visit(a.user, "GET", f"/tickets/{ticket}", f"traffic-{ticket}")
        if status == 0:
            return not_running()
        bad += status != 200
        print(f"{ticket:<12}{status:>7}  {what_was_shown(html) if status == 200 else '-'}")
    return 0 if not bad else 1


def cmd_outcome(a, cfg: Settings) -> int:
    if a.user not in PRINCIPALS:
        print(f"SKIP observe: {a.user} is not a known user", file=sys.stderr)
        return 2
    tracing.configure(trace_path(cfg), "browser")
    status, _, _ = visit(a.user, "POST", f"/tickets/{a.ticket}/draft", f"outcome-{a.ticket}", body=f"outcome={a.outcome}")
    if status == 0:
        return not_running()
    print(f"POST /tickets/{a.ticket}/draft outcome={a.outcome} as {a.user} -> {status}")
    return 0 if status == 303 else 1


def cmd_report(a, cfg: Settings) -> int:
    spans, m = current_measures(cfg, a.hours_later)
    if a.by == "category":
        print(report.render_categories(report.category_rows(spans)))
        return 0
    rows = report.boundary_rows(spans)
    print(json.dumps({"measures": m, "boundaries": rows}, indent=2) if a.json else report.render_report(m, rows, a.hours_later))
    return 0


def cmd_alert(a, cfg: Settings) -> int:
    _, m = current_measures(cfg, a.hours_later)
    found = rules.alert_for(report.alert_input(m))
    if found is None:
        stale = f"{m['stale']} of {m['synced']} tickets stale" if m["stale"] is not None else "stale data not read"
        print(f"OK no alert: {m['requests']} requests, availability {m['availability_pct']}%, p95 {m['p95_ms']} ms, {stale}")
        return 0
    print(f"ALERT {found['name']}")
    print(f"  what is true       {found['fact']}")
    print(f"  to decide          {found['decide'].removeprefix('Decide: ')}")
    print(f"  if nobody decides  {found['if_ignored']}")
    print(f"  owner              {found['owner']}")
    return 1


def cmd_metrics() -> int:
    try:
        c = http.client.HTTPConnection(HOST, PORT, timeout=10)
        c.request("GET", "/_lab/metrics")
        r = c.getresponse()
        data = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError):
        return not_running()
    print(f"{'metric':<26}{'attributes':<28}value")
    for row in data["metrics"]:
        attrs = ", ".join(f"{k}={v}" for k, v in row["attributes"].items()) or "-"
        value = row["value"] if "value" in row else f"count {row['count']}, sum {round(row['sum'])} {row['unit']}"
        print(f"{row['name']:<26}{attrs:<28}{value}")
    return 0


def cmd_reset(cfg: Settings) -> int:
    path = trace_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")
    print(f"cleared: {shown(path)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    a = build().parse_args(argv)
    cfg = Settings.from_env()
    if a.command == "request":
        return cmd_request(a, cfg)
    if a.command == "traces":
        return cmd_traces(cfg)
    if a.command == "trace":
        return cmd_trace(a, cfg)
    if a.command == "seen":
        return cmd_seen(a, cfg)
    if a.command == "check":
        return cmd_check(cfg)
    if a.command == "traffic":
        return cmd_traffic(a, cfg)
    if a.command == "outcome":
        return cmd_outcome(a, cfg)
    if a.command == "report":
        return cmd_report(a, cfg)
    if a.command == "alert":
        return cmd_alert(a, cfg)
    if a.command == "metrics":
        return cmd_metrics()
    return cmd_reset(cfg)


if __name__ == "__main__":
    sys.exit(main())
