"""What /health says when it also asks about the data (module 17, optional section). Pure: nothing is running."""
from app.incident.health import verdict


def test_a_young_copy_is_ok():
    assert verdict(3, 60) == "ok"


def test_the_limit_itself_is_ok():
    assert verdict(60, 60) == "ok"


def test_an_old_copy_is_degraded():
    assert verdict(181, 60) == "degraded"


def test_no_copy_to_measure_is_degraded():
    assert verdict(None, 60) == "degraded"
