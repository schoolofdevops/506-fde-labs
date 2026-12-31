"""Check the module 8 work.

Usage: uv run python scripts/check_m8.py [core|schema|map] [--root DIR]   (default: core)

core    your connector reads every page, does not duplicate on a second run, waits and retries on a 429,
        holds back conflicting copies with a reason, keeps its report fields, and starts again from a saved position.
schema  (optional) a changed field name is reported and the records are held back
map     (optional) your m8/map_ids.py maps the three tickets to a plan and a document version

Needs the sandbox ticketing API (port 8610) and the lab database (port 5460) running. It EMPTIES the connector's
four tables first (never the customer's data) and turns the sandbox faults on and off, so it can run again and give
the same answer. --root DIR checks the app in DIR/app instead of this folder (used by the lab's own tests).
Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m8-..., FAIL m8-...: ... or SKIP m8-...: ...
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fieldkit import services  # noqa: E402

TOKEN = "lab-sandbox-token-not-real"
EXPECTED_MAP = [
    ["TKT-48213", "CUS-1042", "enterprise", "DOC-101", "2"],
    ["TKT-48377", "CUS-2210", "standard", "DOC-204", "2"],
    ["TKT-48590", "CUS-0877", "standard", "DOC-310", "1"],
]


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m8check-"))
        base = {k: os.environ[k] for k in ("HOME", "PATH", "TERM", "LANG") if k in os.environ}
        self.env = {**base, "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "TICKETING_API_TOKEN": TOKEN,
                    "TICKETING_BASE_URL": f"http://127.0.0.1:{services.port_of('ticketing')}",
                    "APP_LOG_FILE": str(self.tmp / "app.log"),
                    "APP_DB_DSN": f"postgresql://lab:lab@127.0.0.1:{services.port_of('postgres')}/fde"}

    def run(self, *args: str, timeout: int = 90) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=self.root, env=self.env, capture_output=True, text=True, timeout=timeout)

    def connector(self, *args: str) -> subprocess.CompletedProcess:
        return self.run("-m", "app.connector", *args)

    def sync_json(self, *args: str) -> tuple[int, dict | None]:
        p = self.connector("sync", "--json", *args)
        try:
            return p.returncode, json.loads(p.stdout)
        except ValueError:
            return p.returncode, None

    def count(self) -> int | None:
        p = self.run("-c", "import psycopg, os; c = psycopg.connect(os.environ['APP_DB_DSN'], options='-c search_path=app'); "
                           "print(c.execute('SELECT count(*) FROM synced_tickets').fetchone()[0])")
        return int(p.stdout.strip()) if p.returncode == 0 and p.stdout.strip().isdigit() else None


def fault(name: str) -> None:
    services.send_fault("ticketing", name)


def fresh(e: Env, *faults: str) -> None:
    fault("off")
    for f in faults:
        fault(f)
    e.connector("migrate")
    e.connector("clear")


def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", "app/tests/test_connector.py", "-q", "-p", "no:cacheprovider", timeout=180)
    tail = (p.stdout.strip().splitlines() or ["no output"])[-1]
    return None if p.returncode == 0 else f"the connector tests fail ({tail})"


def part_pages(e: Env) -> str | None:
    fresh(e)
    code, rep = e.sync_json("--full")
    if rep is None:
        return f"the sync did not finish (exit {code})"
    if rep["source_count"] != 60:
        return f"it read {rep['source_count']} tickets and the sandbox holds 60"
    return None if e.count() == 60 else f"{e.count()} rows stored, expected 60"


def part_repeat(e: Env) -> str | None:
    fresh(e)
    e.sync_json("--full")
    code, rep = e.sync_json("--full")
    if rep is None:
        return f"the second sync did not finish (exit {code})"
    if (rep["inserted"], rep["updated"]) != (0, 0) or rep["skipped_duplicate"] != rep["source_count"]:
        return f"a second run changed rows (inserted {rep['inserted']}, updated {rep['updated']})"
    n = e.count()
    return None if n == 60 else f"{n} rows stored after two runs, expected 60"


def part_retry(e: Env) -> str | None:
    fresh(e, "rate_limit")
    code, rep = e.sync_json("--full")
    if rep is None:
        return f"a 429 stopped the run (exit {code}): wait Retry-After and try again"
    return None if rep["retries"] >= 1 and rep["source_count"] == 60 else f"retries {rep['retries']}, read {rep['source_count']}"


def part_quarantine(e: Env) -> str | None:
    fresh(e, "duplicate_events")
    code, rep = e.sync_json("--full")
    fault("off")
    if rep is None:
        return f"the sync did not finish (exit {code})"
    want = dict(source_count=63, synced=59, skipped_duplicate=2, quarantined=2, by_reason={"conflicting_copies": 2})
    got = {k: rep[k] for k in want}
    if got != want:
        return f"expected {want}, got {got}"
    if not rep["balanced"]:
        return "the numbers do not add up"
    q = e.connector("quarantine")
    return None if "conflicting_copies" in q.stdout and "Nobody can tell" in q.stdout else "the quarantine list does not say why"


def part_report(e: Env) -> str | None:
    fresh(e)
    code, rep = e.sync_json("--full")
    if rep is None:
        return f"the sync did not finish (exit {code})"
    missing = [k for k in ("source_count", "synced", "skipped_duplicate", "quarantined", "by_reason", "run_id", "finished_at") if k not in rep]
    if missing:
        return "the report lacks " + ", ".join(missing)
    if not str(rep["finished_at"]).endswith("Z") or not str(rep["run_id"]).startswith("run-"):
        return "run_id or finished_at has the wrong form"
    saved = json.loads(e.connector("report", "--json").stdout or "{}")
    return None if saved.get("run_id") == rep["run_id"] else "the report command does not show the last run"


def part_incremental(e: Env) -> str | None:
    fresh(e)
    e.sync_json()
    code, rep = e.sync_json()
    if rep is None:
        return f"the second sync did not finish (exit {code})"
    if not rep["since"] or rep["source_count"] > 3 or (rep["inserted"], rep["updated"]) != (0, 0):
        return f"an incremental run should start at the saved position (since {rep['since']}, read {rep['source_count']})"
    return None


def part_schema(e: Env) -> str | None:
    fresh(e, "schema_change")
    code, rep = e.sync_json("--full")
    fault("off")
    if rep is None:
        return f"the sync did not finish (exit {code})"
    if rep["schema"] != {"missing": ["modified_at"], "new": ["updated_at"]}:
        return f"the report does not name the changed field: {rep['schema']}"
    if rep["quarantined"] != rep["source_count"] or rep["by_reason"] != {"missing_field": rep["source_count"]}:
        return "records with a missing field were not all held back"
    return None if e.count() == 0 else "records with a missing field were stored"


def part_map(e: Env) -> str | None:
    fresh(e)
    e.sync_json("--full")
    p = e.run("m8/map_ids.py")
    out = e.root / "m8" / "id-map.csv"
    if not out.is_file():
        return "m8/id-map.csv was not written: " + (p.stderr.strip().splitlines() or ["no error text"])[-1]
    with out.open(newline="") as f:
        rows = [list(r.values()) for r in csv.DictReader(f)]
    return None if rows == EXPECTED_MAP else f"expected {EXPECTED_MAP}, got {rows}"


GROUPS = {
    "core": [("tests", part_tests), ("pages", part_pages), ("repeat", part_repeat), ("retry", part_retry),
             ("quarantine", part_quarantine), ("report", part_report), ("incremental", part_incremental)],
    "schema": [("schema", part_schema)],
    "map": [("map", part_map)],
}
FINAL = {"core": "m8-connector", "schema": "m8-schema", "map": "m8-map"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m8-connector: usage: check_m8.py [core|schema|map] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m8-connector: use core, schema or map")
        return 2
    down = [s for s in ("ticketing", "postgres") if not services.reachable(s)]
    if down:
        hint = {"ticketing": "make m8-ticketing", "postgres": "make db-up"}
        print(f"SKIP {FINAL[which]}: not running: " + ", ".join(f"{s} (start it with: {hint[s]})" for s in down))
        return 2
    if not (root / "app" / "connector").is_dir():
        print(f"SKIP {FINAL[which]}: there is no app/connector in {root}")
        return 2
    e = Env(root)
    if e.connector("migrate").returncode != 0:
        print(f"SKIP {FINAL[which]}: the connector could not open the database or create its tables")
        return 2
    failed = []
    try:
        for name, fn in GROUPS[which]:
            problem = fn(e)
            if problem:
                failed.append(name)
                print(f"FAIL {name}: {problem}")
            else:
                print(f"PASS {name}")
    finally:
        fault("off")
    if failed:
        print(f"FAIL {FINAL[which]}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {FINAL[which]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
