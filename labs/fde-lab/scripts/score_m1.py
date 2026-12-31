"""Score the module 1 diagnostic. Usage: uv run python scripts/score_m1.py [DIR] [--start DIR]

Four parts, 25 points each, pass mark 75. It reads your files and never edits them.
  client      fetch_orders() returns all 23 orders although page 2 answers 429 first
  join        revenue_by_region() counts each shipped order once, however many parcels it left in
  regression  your tests pass, you added at least one, and they FAIL when the old join is put back
  web         the page at / is a table with every region and its revenue

Exit 0 pass, 1 below the pass mark, 2 cannot tell (folder or starter missing).
The last line is PASS m1-diagnostic or FAIL m1-diagnostic: ...
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mocks.diag_orders.app import ORDERS  # noqa: E402
from mocks.diag_orders.testing import running_mock  # noqa: E402

PASS_MARK = 75


def run(cmd, cwd, env=None, timeout=60):
    e = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1", **(env or {})}
    try:
        p = subprocess.run(cmd, cwd=cwd, env=e, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        return 124, "timed out"


def oracle(directory: Path) -> list[dict]:
    """The right answer, worked out the plain way with no SQL: each shipped order once."""
    with open(directory / "data" / "shipments.csv", newline="") as f:
        shipped = {r["order_id"] for r in csv.DictReader(f)}
    out: dict[str, dict] = {}
    for o in ORDERS:
        if o["id"] in shipped:
            row = out.setdefault(o["region"], {"region": o["region"], "orders": 0, "revenue": 0.0})
            row["orders"] += 1
            row["revenue"] = round(row["revenue"] + o["amount"], 2)
    return [out[k] for k in sorted(out)]


def part_client(d: Path):
    with running_mock() as url:
        code, out = run([sys.executable, "-c", "import client; o = client.fetch_orders(); print(len(o), len({x['id'] for x in o}))"], d, {"ORDERS_API": url})
    if code == 0 and out.strip().endswith("23 23"):
        return True, "all 23 orders, each once"
    return False, "fetch_orders() did not return 23 distinct orders: " + (out.strip().splitlines() or ["no output"])[-1]


def part_join(d: Path):
    code, out = run([sys.executable, "-c", (
        "import json, report; from mocks.diag_orders.app import ORDERS;"
        "print(json.dumps(report.revenue_by_region(ORDERS, report.load_shipments())))")], d)
    if code != 0:
        return False, "report.py failed: " + (out.strip().splitlines() or [""])[-1]
    try:
        got = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return False, "report.py printed something unexpected"
    want = oracle(d)
    simple = [{"region": r["region"], "orders": r["orders"], "revenue": round(r["revenue"], 2)} for r in got]
    if simple == want:
        return True, f"{sum(r['orders'] for r in want)} shipped orders counted once"
    return False, f"orders counted: {sum(r['orders'] for r in got)}, expected {sum(r['orders'] for r in want)} (a split shipment is probably counted twice)"


def test_count(path: Path) -> int:
    return len(re.findall(r"^def test_", path.read_text(), re.M)) if path.exists() else 0


def part_regression(d: Path, start: Path):
    code, out = run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(d / "test_report.py")], d)
    if code != 0:
        return False, "your tests in test_report.py do not pass yet"
    if test_count(d / "test_report.py") <= test_count(start / "test_report.py"):
        return False, "no new test added to test_report.py"
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        shutil.copy(d / "test_report.py", t)
        shutil.copytree(start / "data", t / "data")
        for name in ("client.py", "report.py"):
            shutil.copy(start / name, t)  # the old, wrong join is put back
        code, _ = run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(t / "test_report.py")], t)
    if code == 0:
        return False, "your tests still pass with the old join, so they do not catch the double count"
    return True, "tests pass, and fail on the old join"


def part_web(d: Path):
    rows = oracle(d)
    code, out = run([sys.executable, "-c", (
        "import json, web; from fastapi.testclient import TestClient;"
        f"rows = json.loads({json.dumps(json.dumps(rows))}); web.load_rows = lambda: rows;"
        "r = TestClient(web.app).get('/'); print(r.status_code); print(r.text)")], d)
    if code != 0:
        return False, "web.py failed: " + (out.strip().splitlines() or [""])[-1]
    missing = [r["region"] for r in rows if r["region"] not in out or f"{r['revenue']:.2f}" not in out]
    if "<table" not in out:
        return False, "the page has no <table>"
    if missing:
        return False, "the table is missing: " + ", ".join(missing)
    return True, "a table with every region and its revenue"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dir", nargs="?", default=str(ROOT / "m1"))
    ap.add_argument("--start", default=str(ROOT.parent / "m1" / "start"))
    a = ap.parse_args(argv)
    d, start = Path(a.dir).resolve(), Path(a.start).resolve()
    for p, what in ((d, "diagnostic folder"), (start, "starter folder")):
        if not p.is_dir():
            print(f"SKIP m1-diagnostic: {what} not found: {p.name}")
            return 2
    parts = [("client", part_client(d)), ("join", part_join(d)), ("regression", part_regression(d, start)), ("web", part_web(d))]
    score = 0
    for name, (ok, why) in parts:
        score += 25 if ok else 0
        print(f"{'PASS' if ok else 'FAIL'} {name:<10} {why}")
    print(f"score: {score}/100 (pass mark {PASS_MARK})")
    if score >= PASS_MARK:
        print("PASS m1-diagnostic")
        return 0
    print(f"FAIL m1-diagnostic: score {score}/100, pass mark {PASS_MARK}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
