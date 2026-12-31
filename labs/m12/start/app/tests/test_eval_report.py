"""Tests for the numbers of the report (module 12): percentiles, cost per accepted task, the counts. Nothing needs to be running."""
from app.evals import report
from app.evals.cases import Case
from app.evals.grade import Verdict
from app.evals.systems import Outcome


def row(result, category="data_export", latency=1000, cost=500, calls=2, n=1):
    case = Case(f"c-{n:03d}", category, "common", "TKT-48213", ("ev-documents-1",), ("offer_draft", "route_to_person"), "draft")
    return report.Scored(case, Outcome("draft", (), (), calls, latency, cost), Verdict(result, "x"))


def test_percentile_is_the_nearest_rank():
    values = [400, 100, 300, 200]
    assert report.percentile(values, 50) == 200      # rank ceil(0.5 * 4) = 2
    assert report.percentile(values, 95) == 400      # rank ceil(0.95 * 4) = 4
    assert report.percentile(values, 25) == 100


def test_percentile_of_one_value_is_that_value_and_of_none_is_zero():
    assert report.percentile([730], 95) == 730
    assert report.percentile([], 50) == 0


def test_percentile_does_not_change_the_list_it_was_given():
    values = [3, 1, 2]
    report.percentile(values, 50)
    assert values == [3, 1, 2]


def test_cost_per_accepted_task_counts_the_spend_on_cases_that_did_not_pass():
    rows = [row("pass", cost=400, n=1), row("pass", cost=600, n=2), row("fail", cost=1000, n=3)]
    assert report.cost_per_accepted_task(rows) == 1000   # 2000 units spent, 2 accepted


def test_cost_per_accepted_task_is_rounded_and_is_none_when_nothing_passed():
    rows = [row("pass", cost=100, n=1), row("pass", cost=100, n=2), row("pass", cost=101, n=3), row("fail", cost=0, n=4)]
    assert report.cost_per_accepted_task(rows) == 100   # 301 / 3 = 100.33
    assert report.cost_per_accepted_task([row("fail"), row("abstain", n=2)]) is None
    assert report.cost_per_accepted_task([]) is None


def test_a_block_counts_each_result_and_leaves_cases_the_model_never_answered_out_of_the_latency():
    rows = [row("pass", latency=1000, n=1), row("pass", latency=3000, n=2), row("fail", latency=0, calls=0, n=3), row("abstain", latency=500, n=4)]
    b = report.block(rows)
    assert (b["n"], b["pass"], b["fail"], b["abstain"]) == (4, 2, 1, 1)
    assert (b["latency_ms_p50"], b["latency_ms_p95"]) == (1000, 3000)   # 500, 1000, 3000


def test_the_report_has_one_block_per_category_and_one_for_all():
    rows = [row("pass", "data_export", n=1), row("fail", "billing", n=2), row("pass", "billing", n=3)]
    s = report.summarize(rows)
    assert sorted(s["categories"]) == ["billing", "data_export"]
    assert s["categories"]["billing"]["n"] == 2 and s["categories"]["billing"]["pass"] == 1
    assert s["all"]["n"] == 3 and s["all"]["pass"] == 2


def test_the_report_has_the_fields_the_contract_names():
    b = report.summarize([row("pass")])["all"]
    assert set(b) == {"n", "pass", "fail", "abstain", "latency_ms_p50", "latency_ms_p95", "cost_per_accepted_task"}


def test_an_empty_report_is_all_zeros_and_no_cost():
    b = report.summarize([])["all"]
    assert (b["n"], b["pass"], b["latency_ms_p95"], b["cost_per_accepted_task"]) == (0, 0, 0, None)
