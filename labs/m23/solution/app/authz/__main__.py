"""Command line for the controls. Run from labs/fde-lab/:  uv run python -m app.authz <command>

  migrate                    create the revocation list (safe to repeat) and put back the one revoked user, revoked-user
  probe                      send ten requests as different callers and say which were handled as required (the page must be running)
  injection                  run six recorded answers, written under a planted instruction in an article, through the drafting path
  audit [ticket id]          the audit records (as farah, the security reviewer), oldest first
  trace <request id>         (optional section) the log lines and audit records of one request, with every field the reviewer does not need removed

Exit 0 done, 1 something was not handled as required, 2 cannot tell (page or database not running, bad arguments).
"""
from __future__ import annotations

import sys

import psycopg

from ..actions import service
from ..connector import store as ticket_store
from ..settings import Settings
from . import data, injection, probe, trace

USAGE = "usage: python -m app.authz migrate | probe | injection | audit [ticket id] | trace <request id>"


def _audit(ticket_id: str | None) -> int:
    with service.session("farah") as s:
        rows = s.audit(ticket_id)
    for r in rows:
        print(f"{r['audit_id']:<7} {r['actor']:<13} {r['tenant']:<9} {r['action']:<17} {r['target']:<10} {r['decision']:<8} "
              f"{r['reason'] or '-':<18} {','.join(r['evidence_ids']) or '-'}")
    print(f"{len(rows)} audit records")
    return 0


def _trace(request_id: str) -> int:
    cfg = Settings.from_env()
    text = cfg.log_file.read_text(encoding="utf-8") if cfg.log_file.is_file() else ""
    lines = trace.for_request(text, request_id)
    for line in lines:
        print(" ".join(f"{k}={v}" for k, v in line.items()))
    conn = ticket_store.connect(cfg.db_dsn)
    try:
        rows = conn.execute("SELECT 'aud-' || n, actor, tenant, action, target, decision, reason, evidence_ids FROM audit_log "
                            "WHERE correlation_id = %s ORDER BY n", (request_id,)).fetchall()
    finally:
        conn.close()
    for r in rows:
        print(f"audit {r[0]} actor={r[1]} tenant={r[2]} action={r[3]} target={r[4]} decision={r[5]} reason={r[6] or '-'} evidence={','.join(r[7]) or '-'}")
    print(f"{len(lines)} log lines and {len(rows)} audit records for request {request_id}")
    return 0 if lines or rows else 1


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] not in ("migrate", "probe", "injection", "audit", "trace") or len(args) > 2 \
            or (args[0] in ("migrate", "probe", "injection") and len(args) != 1) or (args[0] == "trace" and len(args) != 2):
        print(USAGE, file=sys.stderr)
        return 2
    try:
        if args[0] == "probe":
            return probe.run()
        if args[0] == "injection":
            return injection.main()
        if args[0] == "audit":
            return _audit(args[1] if len(args) == 2 else None)
        if args[0] == "trace":
            return _trace(args[1])
        conn = ticket_store.connect(Settings.from_env().db_dsn)
        try:
            data.migrate(conn)
            data.seed(conn)
        finally:
            conn.close()
        print("migrated: app.revocations (1 revoked user: revoked-user), app.documents.audience")
        return 0
    except psycopg.OperationalError:
        print("SKIP authz: the database is not reachable on 127.0.0.1:5460. Start it with: make db-up", file=sys.stderr)
        return 2
    except psycopg.errors.UndefinedTable:
        print("SKIP authz: this module's tables are missing. Run: make m14-migrate", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
