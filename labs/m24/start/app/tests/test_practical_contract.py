"""The connector contract of module 22 (the same six tests), run for a third source: the ERP of Marlow Pumps (module 23).

The six tests are the ones in test_connector_contract.py, imported and not copied. Only the source and its profile change.
Run them from labs/fde-lab/ with:
    uv run pytest app/tests/test_practical_contract.py -vv --tb=no -rN
"""
import pytest

from app.practical import data
from app.reuse import profile
from app.tests.test_connector_contract import (  # noqa: F401  (pytest collects the imported tests here, with this module's `case`)
    Case, test_a_clean_source_holds_nothing_back, test_a_record_with_a_bad_id_is_held_as_a_bad_id, test_a_repeat_is_counted_once,
    test_every_page_is_read, test_every_status_and_every_time_is_in_the_form_the_profile_promises,
    test_one_rate_limit_is_retried_once_and_no_record_is_lost)
import app.tests.test_connector_contract as contract
from mocks.erp import seed
from mocks.erp.testing import running_mock as erp_mock



@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.setattr(contract, "TOKEN", data.DEFAULT_TOKEN)   # `read` in the first contract module sends this token; put back after each test
    path = data.PROFILE_FILE
    if not path.is_file():
        pytest.fail(f"{path.as_posix()} is not there: run uv run python -m app.practical init")
    d = profile.read_dict(path)
    if profile.problems(d):
        pytest.fail(f"the profile erp has {profile.summary(d)}: run uv run python -m app.practical profile erp")
    with erp_mock() as url:
        yield Case(profile.from_dict(d, "erp"), url, seed.purchase_orders(), tmp_path / "reuse.log")
