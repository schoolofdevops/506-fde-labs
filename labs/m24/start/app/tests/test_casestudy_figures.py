"""Module 24, test first: the two counted figures, the simulated figure from one whole-number assumption, and the outcomes file. Pure: seeded data in, text out.

Every figure is counted from the seeded data of the practice ERP (module 23) and rounded half up with whole numbers only, so it is the same on every machine.
"""
from app.casestudy import figures
from mocks.erp import seed


def test_stockout_item_days_counts_the_zero_counts_whether_they_are_numbers_or_text():
    assert figures.stockout_item_days([{"on_hand": 0}, {"on_hand": 5}, {"on_hand": "0"}, {"on_hand": "12"}]) == 2


def test_expedited_orders_counts_each_order_once_and_reads_yes_true_and_1():
    rows = [{"po_id": "PO-1", "expedited": True}, {"po_id": "PO-1", "expedited": True}, {"po_id": "PO-2", "expedited": "yes"},
            {"po_id": "PO-3", "expedited": "no"}, {"po_id": "PO-4", "expedited": "1"}, {"po_id": "PO-5", "expedited": False}]
    assert figures.expedited_orders(rows) == 3


def test_the_seeded_data_gives_17_stockout_item_days_and_4_expedited_orders():
    assert figures.stockout_item_days(seed.snapshots()) == 17
    assert figures.expedited_orders(seed.purchase_orders()) == 4


def test_the_simulated_figure_rounds_half_up_with_whole_numbers():
    assert [figures.avoided(17, 60), figures.simulated_after(17, 60)] == [10, 7]
    assert [figures.avoided(4, 60), figures.simulated_after(4, 60)] == [2, 2]
    assert [figures.avoided(1, 50), figures.simulated_after(1, 50)] == [1, 0]     # 0.5 rounds up
    assert [figures.avoided(5, 50), figures.simulated_after(5, 50)] == [3, 2]     # 2.5 rounds up
    assert figures.simulated_after(0, 60) == 0 and figures.simulated_after(9, 0) == 9 and figures.simulated_after(9, 100) == 0


def test_an_assumption_outside_0_to_100_is_refused():
    for bad in (-1, 101, 60.5, "60"):
        try:
            figures.simulated_after(10, bad)
        except ValueError as e:
            assert "whole number from 0 to 100" in str(e)
        else:
            raise AssertionError(f"{bad!r} was accepted")


def test_the_outcome_rows_are_labelled_simulated_and_name_their_assumption():
    rows = figures.outcome_rows(seed.snapshots(), seed.purchase_orders(), 60, 8)
    assert [(r["measure"], r["before"], r["after"], r["target"]) for r in rows] == [("stockout item-days", 17, 7, "8"), ("expedited purchase orders", 4, 2, "-")]
    assert all(r["basis"] == "simulated" and r["assumption"] == "earlier_flag_share_percent = 60" for r in rows)


def test_the_outcomes_file_round_trips_and_has_one_header():
    rows = figures.outcome_rows(seed.snapshots(), seed.purchase_orders(), 60, None)
    text = figures.to_csv(rows)
    assert text.splitlines()[0] == "measure,before,after,target,basis,assumption"
    assert text.endswith("\n") and all(l == l.rstrip() for l in text.splitlines())
    back = figures.from_csv(text)
    assert [(r["measure"], r["before"], r["after"], r["target"]) for r in back] == [("stockout item-days", "17", "7", "-"), ("expedited purchase orders", "4", "2", "-")]


def test_compare_passes_figures_that_match_the_data_and_names_each_that_does_not():
    snaps, orders = figures.snapshots_csv(seed.snapshots()), figures.orders_csv(seed.purchase_orders())
    rows = figures.from_csv(figures.to_csv(figures.outcome_rows(seed.snapshots(), seed.purchase_orders(), 60, 8)))
    assert figures.compare(rows, snaps, orders, 60) == []
    rows[0]["before"] = "13"
    rows[1]["after"] = "3"
    problems = figures.compare(rows, snaps, orders, 60)
    assert len(problems) == 2
    assert "stockout item-days" in problems[0] and "13" in problems[0] and "17" in problems[0]
    assert "expedited purchase orders" in problems[1] and "after" in problems[1]


def test_compare_says_so_when_a_measure_is_missing():
    snaps, orders = figures.snapshots_csv(seed.snapshots()), figures.orders_csv(seed.purchase_orders())
    assert figures.compare([], snaps, orders, 60) == ["outcomes.csv has no row for stockout item-days", "outcomes.csv has no row for expedited purchase orders"]


def test_the_target_is_read_from_the_pass_condition_of_the_acceptance_test():
    text = "# Acceptance test\n\n## Measure\nx\n\n## Pass condition\nOn the same 28 days, stockout item-days fall from 17 to at most 8, and nothing else.\n\n## Unit of measure\nPieces, at most 99\n"
    assert figures.target_from(text) == 8
    assert figures.target_from("## Pass condition\nfrom 17 to no more than 1,200\n") == 1200
    assert figures.target_from("## Pass condition\nit works better\n") is None
    assert figures.target_from("") is None
