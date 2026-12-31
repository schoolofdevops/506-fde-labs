"""The metric instruments (module 16, optional section): counters and a histogram held in the page's memory."""
from app.observe.meter import Meters


def row(rows, name, **attributes):
    return next(r for r in rows if r["name"] == name and r["attributes"] == attributes)


def test_counters_add_up_by_attribute_and_the_histogram_keeps_a_count_and_a_sum():
    m = Meters()
    m.requests.add(1, {"status_class": "2xx"})
    m.requests.add(1, {"status_class": "2xx"})
    m.requests.add(1, {"status_class": "5xx"})
    m.duration.record(10.0)
    m.duration.record(30.0)
    m.spend.add(839)
    rows = m.snapshot()
    m.shutdown()
    assert row(rows, "app.requests", status_class="2xx")["value"] == 2
    assert row(rows, "app.requests", status_class="5xx")["value"] == 1
    assert row(rows, "app.model.cost_units")["value"] == 839
    h = row(rows, "app.request.duration")
    assert h["count"] == 2 and h["sum"] == 40.0 and h["unit"] == "ms"


def test_nothing_recorded_gives_no_rows():
    m = Meters()
    assert m.snapshot() == []
    m.shutdown()
