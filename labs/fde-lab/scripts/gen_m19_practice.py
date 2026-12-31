"""Generate the practice weeks for module 19: seeded practice data, not Corvane's.

Usage: python3 scripts/gen_m19_practice.py <output.csv>      (standard library only; uses random.random() only)

Eight weeks of 70 cases, five case types, two experience levels. The file is committed as app/metrics/practice_cases.csv, so the lab
never needs to run this script; a test only checks that it still writes the same bytes.

What is built into the data, on purpose, so a learner can see it:
- weeks 1 to 4: nobody is shown the assist. From week 5 the opt-in group is shown it on eligible cases, and new analysts are in that
  group far more often than experienced ones.
- the mix of case types changes between week 4 and week 5 (more how_to, fewer bug_report).
- new analysts take longer on every case (a factor of 1.45); a draft that is accepted (as is or edited) takes 35 percent less time.
- the chance that a finished case is reopened depends on the case type only (the pack's own figures from module 5), never on the assist.
"""
from __future__ import annotations

import csv
import random
import sys
from pathlib import Path

SEED = 19
WEEKS = 8
PER_WEEK = 70
CATS = ["how_to", "billing", "data_export", "login_access", "bug_report"]
MIX_BEFORE = [0.10, 0.22, 0.25, 0.20, 0.23]
MIX_AFTER = [0.30, 0.22, 0.22, 0.18, 0.08]
MEDIAN = {"how_to": 14, "billing": 22, "data_export": 26, "login_access": 20, "bug_report": 55}
REOPEN = {"how_to": 0.05, "billing": 0.08, "data_export": 0.07, "login_access": 0.09, "bug_report": 0.30}
ELIGIBLE = {"how_to": 0.85, "billing": 0.60, "data_export": 0.50, "login_access": 0.55, "bug_report": 0.10}
LEVEL_NEW = 0.40
FACTOR = {"new": 1.45, "experienced": 1.0}
SHOWN = {"new": 0.80, "experienced": 0.30}
USED = {"new": 0.85, "experienced": 0.60}
OUTCOME = {"new": (0.35, 0.45), "experienced": (0.25, 0.45)}   # sent as is, sent with edits; the rest are rejected
COMPLETED = 0.97
FIELDS = ["case_id", "week", "category", "level", "eligible", "exposed", "used", "as_is", "edited", "rejected", "completed", "minutes", "reopened"]


def pick(r: random.Random, weights: list[float]) -> str:
    x, acc = r.random(), 0.0
    for c, w in zip(CATS, weights):
        acc += w
        if x < acc:
            return c
    return CATS[-1]


def rows() -> list[dict]:
    r = random.Random(SEED)
    out, n = [], 0
    for week in range(1, WEEKS + 1):
        for _ in range(PER_WEEK):
            n += 1
            cat = pick(r, MIX_BEFORE if week <= 4 else MIX_AFTER)
            level = "new" if r.random() < LEVEL_NEW else "experienced"
            eligible = r.random() < ELIGIBLE[cat]
            exposed = eligible and week >= 5 and r.random() < SHOWN[level]
            used = exposed and r.random() < USED[level]
            as_is = edited = rejected = False
            if used:
                x = r.random()
                a, b = OUTCOME[level]
                if x < a:
                    as_is = True
                elif x < a + b:
                    edited = True
                else:
                    rejected = True
            noise = 0.55 + 0.9 * (r.random() + r.random() + r.random()) / 3
            done = r.random() < COMPLETED
            reopened = done and r.random() < REOPEN[cat]
            m = MEDIAN[cat] * FACTOR[level] * noise
            if as_is or edited:
                m *= 0.65
            elif rejected:
                m *= 1.05
            out.append({"case_id": f"P-{n:04d}", "week": week, "category": cat, "level": level, "eligible": int(eligible),
                        "exposed": int(exposed), "used": int(used), "as_is": int(as_is), "edited": int(edited), "rejected": int(rejected),
                        "completed": int(done), "minutes": max(3, int(m + 0.5)) if done else "", "reopened": int(reopened)})
    return out


def write(path: str | Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 scripts/gen_m19_practice.py <output.csv>")
    write(sys.argv[1])
