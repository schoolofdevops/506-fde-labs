from app.exercise.answer import changed_answer
from app.exercise.orders import read_order


def test_a_no_from_the_erp_is_not_expedited():
    record = changed_answer()["orders"][0]
    assert record["expedited"] == "N"
    assert read_order(record).expedited is False
