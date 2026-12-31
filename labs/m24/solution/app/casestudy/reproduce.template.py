"""Recount the figures of this case study from the files in data/ and compare them with outcomes.csv. Needs only python3: no install, no network.

Run it from any folder:  python3 reproduce.py
Every name, part and figure here is synthetic. The "after" figures are simulated: the counted figure with one assumption applied (assumptions.json), never
measured at a customer. The last line says PASS or FAIL; the exit code is 0 or 1.
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NEEDED = ("data/warehouse_counts.csv", "data/purchase_orders.csv", "assumptions.json", "outcomes.csv")
KEY = "earlier_flag_share_percent"


def path(name):
    return os.path.join(HERE, *name.split("/"))


def read_rows(name):
    with open(path(name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def counted(snapshots, orders):
    stockouts = sum(1 for r in snapshots if r["on_hand"].strip() == "0")
    expedited = len({r["po_id"] for r in orders if r["expedited"].strip().lower() in ("true", "yes", "1")})
    return [("stockout item-days", stockouts), ("expedited purchase orders", expedited)]


def simulated(before, percent):
    return before - (before * percent + 50) // 100     # whole numbers only, rounded half up


def main():
    missing = [n for n in NEEDED if not os.path.isfile(path(n))]
    if missing:
        for n in missing:
            print("FAIL reproduce: %s is not in this clone." % n)
        print("If it is in the folder this clone came from, git may be ignoring it. In that folder, run: git check-ignore -v %s" % missing[0])
        return 1
    try:
        with open(path("assumptions.json"), encoding="utf-8") as f:
            percent = json.load(f)[KEY]
        if not isinstance(percent, int) or isinstance(percent, bool) or not 0 <= percent <= 100:
            raise ValueError("not a whole number from 0 to 100")
    except (ValueError, KeyError) as e:
        print("FAIL reproduce: assumptions.json must hold a whole number from 0 to 100 under %s (%s)" % (KEY, e))
        return 1
    outcomes = {r["measure"]: r for r in read_rows("outcomes.csv")}
    rows, problems = [], []
    for name, before in counted(read_rows("data/warehouse_counts.csv"), read_rows("data/purchase_orders.csv")):
        after = simulated(before, percent)
        rows.append((name, before, after))
        said = outcomes.get(name)
        if said is None:
            problems.append("%s: outcomes.csv has no row for it" % name)
            continue
        if said["before"].strip() != str(before):
            problems.append("%s: outcomes.csv says before %s, the data gives %d" % (name, said["before"].strip(), before))
        if said["after"].strip() != str(after):
            problems.append("%s: outcomes.csv says after %s, the data and the assumption give %d" % (name, said["after"].strip(), after))
    width = max(len(n) for n, _, _ in rows)
    for name, before, after in rows:
        print("%s  counted %d, simulated %d (assumption: %s = %d)" % (name.ljust(width), before, after, KEY, percent))
    if problems:
        for p in problems:
            print("FAIL reproduce: " + p)
        return 1
    print("PASS reproduce: %d of %d outcomes match the data (the after figures are simulated)" % (len(rows), len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
