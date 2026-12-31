"""Open one ticket page with a known correlation id, then show the log lines from both services in time order.

Usage: uv run python scripts/trace_ticket.py TKT-48213 [--id lab-trace-1] [--app-url http://127.0.0.1:8600]

It reads var/app.log and var/ticketing.log. Exit 0 pass, 1 fail (a service never logged the id), 2 cannot tell
(the app is not running or a log file is missing). The last line is PASS trace-ticket, FAIL trace-ticket: ... or SKIP trace-ticket: ...
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fieldkit.services import port_of  # noqa: E402


def read_lines(path: Path, cid: str) -> list[dict]:
    out = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if line.get("correlation_id") == cid:
            out.append(line)
    return out


def seconds(ts: str) -> float:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ").timestamp()


def describe(line: dict) -> str:
    where = f"{line.get('method', '')} {line.get('path', '')}".strip()
    if line["event"] == "request_received":
        return where
    tail = f"-> {line['status']} in {line['duration_ms']} ms"
    if line["event"] == "request_done":
        return f"{where} {tail}, actor {line.get('actor')}"
    if line["event"] == "ticketing_call":
        return f"{line['path']} {tail}"
    return f"{where} {tail}"


def table(lines: list[dict]) -> list[str]:
    first = seconds(lines[0]["ts"])
    rows = ["time       service    event             what happened"]
    for l in lines:
        off = "+%.1f ms" % ((seconds(l["ts"]) - first) * 1000)
        rows.append(f"{off:<10} {l['service']:<10} {l['event']:<17} {describe(l)}")
    return rows


def run(ticket: str, cid: str, app_url: str, app_log: Path, ticketing_log: Path, wait: float = 2.0) -> tuple[int, str]:
    head = [f"GET {app_url}/tickets/{ticket}", f"X-Correlation-ID: {cid}"]
    try:
        r = httpx.get(f"{app_url}/tickets/{ticket}", headers={"X-Correlation-ID": cid}, timeout=10)
    except httpx.HTTPError:
        return 2, "\n".join(head + [f"SKIP trace-ticket: the app is not answering at {app_url}. Start it with: make m7-app"])
    head.append(f"answer: {r.status_code}")
    deadline = time.time() + wait
    lines: list[dict] = []
    while True:
        both = {p: read_lines(p, cid) for p in (app_log, ticketing_log) if p.is_file()}
        lines = [l for found in both.values() for l in found]
        done = len(both) == 2 and any(l["event"] == "request_done" for l in lines) and any(l["service"] == "ticketing" for l in lines)
        if done or time.time() > deadline:
            break
        time.sleep(0.05)
    missing = [p.name for p in (app_log, ticketing_log) if not p.is_file()]
    if missing:
        return 2, "\n".join(head + [f"SKIP trace-ticket: no log file {', '.join(missing)}. Are both services writing to var/?"])
    services = sorted({l["service"] for l in lines})
    for need in ("app", "ticketing"):
        if need not in services:
            return 1, "\n".join(head + [f"FAIL trace-ticket: the {need} log has no line with the id {cid}"])
    lines.sort(key=lambda l: l["ts"])
    final = f"PASS trace-ticket: {len(lines)} log lines from {len(services)} services carry the id {cid}"
    return 0, "\n".join(head + [""] + table(lines) + ["", final])


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("ticket")
    p.add_argument("--id", dest="cid")
    p.add_argument("--app-url", default=f"http://127.0.0.1:{port_of('app')}")
    a = p.parse_args(argv)
    cid = a.cid or f"trace-{a.ticket}"
    code, text = run(a.ticket, cid, a.app_url.rstrip("/"),
                     Path(os.environ.get("M7_APP_LOG", ROOT / "var" / "app.log")),
                     Path(os.environ.get("M7_TICKETING_LOG", ROOT / "var" / "ticketing.log")))
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
