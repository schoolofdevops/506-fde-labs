"""Module 25, the timed exercise: the purchase-order answer of the practice ERP changed, and the tests that read it do not all pass.

Pure: no service. The answers are built from the seeded data of the practice ERP (module 23), the same records the ERP serves.
In the starting files two of these six tests fail. Read the failing ones first, look at the real answer, then find the cause.
"""
from app.exercise.answer import changed_answer, old_answer
from app.exercise.orders import expedited_orders, read_orders
from mocks.erp import seed

FLAGGED = sorted({p["po_id"] for p in seed.purchase_orders() if p["expedited"]})


def test_every_order_of_the_answer_is_read_once():
    assert len(read_orders(changed_answer())) == len({p["po_id"] for p in seed.purchase_orders()})


def test_four_orders_are_expedited():
    assert len(expedited_orders(read_orders(changed_answer()))) == 4


def test_the_rush_list_names_the_four_flagged_orders():
    assert expedited_orders(read_orders(changed_answer())) == FLAGGED


def test_the_old_answer_still_reads():
    assert expedited_orders(read_orders(old_answer())) == FLAGGED


def test_quantities_and_dates_come_through():
    first = read_orders(changed_answer())[0]
    assert (first.po_id, first.qty, first.promised_date) == ("PO-20101", 5, "2026-11-21")


def test_an_order_sent_again_keeps_its_latest_record():
    latest = {}
    for p in seed.purchase_orders():
        latest[p["po_id"]] = p
    assert {o.po_id: o.promised_date for o in read_orders(changed_answer())} == {k: v["promised_date"] for k, v in latest.items()}
