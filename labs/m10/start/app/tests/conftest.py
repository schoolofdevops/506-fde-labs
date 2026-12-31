"""Shared test setup. Each test gets its own copy of the sandbox ticketing API, with its own log files.

Newer Starlette prints a notice about its test client and httpx; pyproject.toml hides it. It is not about this code.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings
from mocks.ticketing.testing import running_mock

TOKEN = "lab-sandbox-token-not-real"


@pytest.fixture
def logs(tmp_path):
    return {"app": tmp_path / "app.log", "ticketing": tmp_path / "ticketing.log"}


@pytest.fixture
def ticketing_url(logs):
    with running_mock(log_file=logs["ticketing"]) as url:
        yield url


@pytest.fixture
def settings(ticketing_url, logs):
    # The tests of the earlier modules run with the model switched off. The module 10 tests turn it on (test_assist.py).
    return Settings(ticketing_base_url=ticketing_url, ticketing_api_token=TOKEN, log_file=logs["app"], request_timeout=5.0,
                    generation_enabled=False)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c
