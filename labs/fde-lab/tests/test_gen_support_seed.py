"""The ticket history seed: deterministic, the right size, and it contains the finding the lab teaches."""
import importlib.util
import statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("gen_support_seed", ROOT / "scripts" / "gen_support_seed.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)

DATA = gen.generate()


def test_same_seed_gives_same_data():
    assert gen.generate() == DATA


def test_committed_sql_matches_generator():
    assert (ROOT / "db" / "02-seed-customer.sql").read_text(encoding="utf-8") == gen.render_sql(DATA)


def test_size_and_ids():
    t = DATA["tickets"]
    assert 2000 <= len(t) <= 8000
    assert len({r["ticket_id"] for r in t}) == len(t)
    assert all(r["ticket_id"].startswith("TKT-") and len(r["ticket_id"]) == 9 for r in t)
    assert all(r["customer_id"].startswith("CUS-") and len(r["customer_id"]) == 8 for r in t)
    assert {r["status"] for r in t} <= {"new", "open", "pending_customer", "resolved", "closed"}


def test_traced_tickets_match_module_4():
    by = {r["ticket_id"]: r for r in DATA["tickets"]}
    assert by["TKT-48213"]["customer_id"] == "CUS-1042" and by["TKT-48213"]["category"] == "data_export"
    assert by["TKT-48377"]["customer_id"] == "CUS-2210" and by["TKT-48377"]["category"] == "login_access"
    assert by["TKT-48590"]["customer_id"] == "CUS-0877" and by["TKT-48590"]["category"] == "billing"
    ts = {r["ticket_id"]: r for r in DATA["time_spent"]}
    assert (ts["TKT-48213"]["queue_minutes"], ts["TKT-48213"]["evidence_minutes"], ts["TKT-48213"]["reply_minutes"]) == (95, 22, 5)
    assert any(e["ticket_id"] == "TKT-48377" and e["kind"] == "reopen" for e in DATA["ticket_events"])


def _by_cat():
    cat = {r["ticket_id"]: r["category"] for r in DATA["tickets"]}
    out = defaultdict(list)
    for r in DATA["time_spent"]:
        out[cat[r["ticket_id"]]].append(r)
    return out


def test_largest_categories_wait_and_gather_evidence_not_write():
    big = [c for c, _ in Counter(r["category"] for r in DATA["tickets"]).most_common(3)]
    for c in big:
        rows = _by_cat()[c]
        q = statistics.median(r["queue_minutes"] for r in rows)
        e = statistics.median(r["evidence_minutes"] for r in rows)
        w = statistics.median(r["reply_minutes"] for r in rows)
        assert q > 5 * w and e > 2 * w


def test_one_category_has_many_handoffs_and_one_many_reopens():
    n = Counter(r["category"] for r in DATA["tickets"])
    cat = {r["ticket_id"]: r["category"] for r in DATA["tickets"]}
    h, ro = Counter(), Counter()
    for e in DATA["ticket_events"]:
        if e["kind"] == "handoff":
            h[cat[e["ticket_id"]]] += 1
        if e["kind"] == "reopen":
            ro[cat[e["ticket_id"]]] += 1
    rate_h = {c: h[c] / n[c] for c in n}
    rate_r = {c: ro[c] / n[c] for c in n}
    assert max(rate_h, key=rate_h.get) == "integrations" and rate_h["integrations"] > 3 * sorted(rate_h.values())[-2]
    assert max(rate_r, key=rate_r.get) == "bug_report" and rate_r["bug_report"] > 2 * sorted(rate_r.values())[-2]


def test_outliers_pull_the_average_far_above_the_median():
    rows = _by_cat()["data_export"]
    q = [r["queue_minutes"] for r in rows]
    assert statistics.mean(q) > 1.5 * statistics.median(q)
    assert max(q) > 10000


def test_some_resolved_tickets_have_no_first_response():
    t = DATA["tickets"]
    miss = [r for r in t if r["status"] in ("resolved", "closed") and r["first_response_at"] is None]
    assert 40 <= len(miss) <= 400
    assert all(r["resolved_at"] is not None for r in miss)
