"""Starts the mock orders API for the tests in this folder. You do not need to edit this file."""
import pytest

from mocks.diag_orders.testing import running_mock


@pytest.fixture
def api_url(monkeypatch):
    with running_mock() as url:
        monkeypatch.setenv("ORDERS_API", url)
        yield url


def pytest_configure(config):
    # Newer Starlette prints a notice about its test client and httpx. It is not about your code.
    config.addinivalue_line("filterwarnings", "ignore:Using .httpx. with .starlette.testclient.*:Warning")
