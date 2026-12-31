"""Check the module 2 work. Usage: uv run python scripts/check_m2.py [DIR]   (default: m2)

It starts its own carrier API, runs your reconciliation and your queue, and reads your files without
editing them. Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m2-queue or FAIL m2-queue: ...
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mocks.carrier.testing import running_mock  # noqa: E402

EXPECTED = {"late": 4, "missing_scan": 5, "split_incomplete": 5}
PROBE = (
    "import json, queue_web as q; o, e, a = q.load(); "
    "print(json.dumps({'queue': q.build_queue(o, e, a), 'evidence': q.evidence_for('ORD-10009', o, e)}))"
)


def run(folder: Path, args: list[str], url: str):
    env = dict(os.environ, CARRIER_API=url)
    p = subprocess.run([sys.executable, *args], cwd=folder, env=env, capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout).strip().splitlines()[-1])
    return json.loads(p.stdout)


def main() -> int:
    folder = (ROOT / (sys.argv[1] if len(sys.argv) > 1 else "m2")).resolve()
    if not (folder / "reconcile.py").is_file() or not (folder / "queue_web.py").is_file():
        print(f"SKIP m2-queue: reconcile.py and queue_web.py not found in {folder.name}/")
        return 2
    problems = []
    with running_mock() as url:
        try:
            report = run(folder, ["reconcile.py", "--json"], url)
            probe = run(folder, ["-c", PROBE], url)
        except Exception as e:  # the learner's code crashed: that is a failure of the work, not of the environment
            print(f"FAIL m2-queue: your code stopped with: {e}")
            return 1

    def part(name: str, ok: bool, good: str, bad: str):
        print(f"{'PASS' if ok else 'FAIL'} {name:<10} {good if ok else bad}")
        if not ok:
            problems.append(name)

    part("duplicates", report["skipped_duplicate"] == 9, "9 repeated events skipped", f"{report['skipped_duplicate']} repeated events skipped, expected 9")
    part("reasons", report["by_reason"] == EXPECTED, f"{report['in_queue']} orders in the queue, by reason {report['by_reason']}", f"by reason {report['by_reason']}, expected {EXPECTED}")
    queue = probe["queue"]
    first = queue[0] if queue else {}
    ordered = [i["reason"] for i in queue] == sorted((i["reason"] for i in queue), key=["missing_scan", "split_incomplete", "late"].index)
    part("priority", bool(queue) and first.get("reason") == "missing_scan" and ordered, f"the queue starts with {first.get('order_id')}, an order nobody can locate", f"the queue starts with {first.get('order_id')} ({first.get('reason')}); an order with a missing scan must come first")
    scans = (probe["evidence"] or {}).get("events", [])
    has_both = any(s.get("source_ts") == "2026-11-18T19:30:00+08:00" and s.get("utc") == "2026-11-18T11:30:00Z" for s in scans)
    part("evidence", len(scans) == 2 and has_both, "ORD-10009 shows 2 scans, each with the hub's time and UTC", f"ORD-10009 shows {len(scans)} scans; expected 2, each with source_ts and utc")
    if problems:
        print(f"FAIL m2-queue: not yet right: {', '.join(problems)}")
        return 1
    print("PASS m2-queue")
    return 0


if __name__ == "__main__":
    sys.exit(main())
