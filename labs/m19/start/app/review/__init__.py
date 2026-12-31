"""Facts for an architecture review. Run from labs/fde-lab/:  uv run python -m app.review <command>

  calls     ask the model endpoint how many completion requests have reached it since it started
  facts     what this application does about each question a security review asks, read from its own code and settings

Nothing here changes anything. `facts` states what the code shows; where nothing is built it says so, in the words
"not built". Exit 0 done, 2 cannot tell (the endpoint or the database is not running).
"""
from __future__ import annotations

import dataclasses
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

import psycopg

from ..ai import assist, switches
from ..ai.egress import decide
from ..connector import store as ticket_store
from ..identity import PRINCIPALS
from ..settings import APP_DIR, Settings

USAGE = "usage: python -m app.review calls | facts"
REMOVES_ROWS = re.compile(r"\b(DELETE\s+FROM|TRUNCATE)\b", re.I)


def count_calls(cfg: Settings, timeout: float = 3.0) -> int:
    """How many completion requests the model endpoint has received since it started (its own count, not ours)."""
    root = cfg.model_base_url.rstrip("/").removesuffix("/v1")
    with urllib.request.urlopen(f"{root}/_lab/calls", timeout=timeout) as r:
        return int(json.load(r)["completions"])


def tables(app_dir: Path = APP_DIR) -> list[str]:
    found = []
    for sql in sorted(app_dir.glob("*/schema.sql")):
        found += re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", sql.read_text(encoding="utf-8"))
    return found


def row_removers(app_dir: Path = APP_DIR) -> list[str]:
    """The files outside the tests that hold a statement which removes rows."""
    out = []
    for p in sorted([*app_dir.rglob("*.py"), *app_dir.rglob("*.sql")]):
        if "tests" in p.parts or "__pycache__" in p.parts:
            continue
        if REMOVES_ROWS.search(p.read_text(encoding="utf-8")):
            out.append(p.relative_to(app_dir).as_posix())
    return out


def collect(cfg: Settings, sw: switches.Switches | None, app_dir: Path = APP_DIR) -> list[tuple[str, list[str]]]:
    """(question, lines) for the seven questions. Every line comes from the code or the settings, not from a note."""
    users = {}
    for user, (tenant, role, kind) in PRINCIPALS.items():
        users.setdefault(tenant, []).append(f"{user} ({role}, {kind})")
    host = lambda url: urlsplit(url).hostname or "?"  # noqa: E731
    fields = ", ".join(assist.EVIDENCE_FIELDS)
    if sw is None:
        verdict = "not read (the database is not running)"
    else:
        try:
            verdict = decide(sw, cfg.model_base_url, cfg.model_allowed_hosts) or "allowed"
        except NotImplementedError:
            verdict = "not decided: decide() in app/ai/egress.py is not written yet"
    secrets = [f.name for f in dataclasses.fields(cfg) if re.search(r"token|key|password|secret", f.name)]
    placeholder = lambda name: "placeholder, not a real credential" if "not-real" in str(getattr(cfg, name)) else "NOT a placeholder: find where it is kept"  # noqa: E731
    removers = row_removers(app_dir)
    retention_fields = [f.name for f in dataclasses.fields(cfg) if "retention" in f.name]
    return [
        ("Identity", [
            "The caller is named by two request headers (user and tenant) and is trusted as given.",
            "Sign-in (a password, a single sign-on token): not built.",
            f"Known callers: {len(PRINCIPALS)} in {len(users)} tenants.",
        ]),
        ("Role mapping", [f"{tenant}: " + ", ".join(names) for tenant, names in sorted(users.items())]
         + ["Roles are fixed in app/identity.py. A mapping from the customer's directory groups to these roles: not built."]),
        ("Data movement", [
            f"To the ticketing system at {host(cfg.ticketing_base_url)}: the ticket id, and a note body when an approved note is written.",
            f"To the model endpoint at {host(cfg.model_base_url)}: the ticket id and subject, and these evidence fields: {fields}.",
            f"Hosts a model call may go to: {', '.join(cfg.model_allowed_hosts)}.",
            f"Stored in {len(tables(app_dir))} tables: {', '.join(tables(app_dir))}.",
        ]),
        ("Retention", [
            f"Retention settings: {len(retention_fields)} (no setting holds a retention period)." if not retention_fields else f"Retention settings: {', '.join(retention_fields)}.",
            "Files with a statement that removes rows: " + (", ".join(removers) or "none") + ".",
            "Deleting a customer's data on request: not built." if not retention_fields else "See the retention settings.",
        ]),
        ("Model access", [
            f"EXTERNAL_MODEL_CALLS: {'not read' if sw is None else ('on' if sw.external else 'off')}.",
            f"GENERATION_ENABLED: {'not read' if sw is None else ('on' if sw.generation else 'off')}.",
            f"A call to {host(cfg.model_base_url)} right now: {verdict}.",
        ]),
        ("Secrets", [f"{n}: {placeholder(n)}." for n in secrets]
         + ["Values are read from the environment or app/.env. A secret store (a vault, a managed secret): not built."]),
        ("Support access", [
            "Accounts for the vendor's own staff (Quillstone): none in app/identity.py.",
            f"Where a person can see what the app did: {cfg.log_file.name} (every request and model call) and the table audit_log (every write attempt).",
            "A time-limited way to let vendor staff in during an incident: not built.",
        ]),
    ]


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] not in ("calls", "facts"):
        print(USAGE, file=sys.stderr)
        return 2
    cfg = Settings.from_env()
    if args[0] == "calls":
        try:
            n = count_calls(cfg)
        except (urllib.error.URLError, OSError, ValueError, KeyError):
            print("SKIP review: the model endpoint did not answer. Start it with: make m13-mocks", file=sys.stderr)
            return 2
        print(f"model endpoint: {n} completion request(s) since it started")
        return 0
    try:
        conn = ticket_store.connect(cfg.db_dsn)
        with conn:
            sw = switches.read(conn, cfg)
    except psycopg.OperationalError:
        sw = None
    for question, lines in collect(cfg, sw):
        print(f"{question}")
        for line in lines:
            print(f"  - {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
