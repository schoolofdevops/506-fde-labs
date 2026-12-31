"""Shared test setup for this folder. You do not need to edit this file."""


def pytest_configure(config):
    # Newer Starlette prints a notice about its test client and httpx. It is not about your code.
    config.addinivalue_line("filterwarnings", "ignore:Using .httpx. with .starlette.testclient.*:Warning")
