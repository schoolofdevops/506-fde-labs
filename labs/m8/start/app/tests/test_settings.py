from pathlib import Path

import pytest

from app.settings import Settings

APP_DIR = Path(__file__).resolve().parent.parent


def test_reads_the_two_required_variables():
    s = Settings.from_env(env_file=None, environ={"TICKETING_BASE_URL": "http://x:1", "TICKETING_API_TOKEN": "t"})
    assert (s.ticketing_base_url, s.ticketing_api_token) == ("http://x:1", "t")
    assert s.request_timeout == 5.0 and s.log_file.name == "app.log" and s.log_file.is_absolute()


def test_a_missing_variable_stops_the_start_with_its_name():
    with pytest.raises(KeyError, match="TICKETING_BASE_URL"):
        Settings.from_env(env_file=None, environ={"TICKETING_URL": "http://x:1", "TICKETING_API_TOKEN": "t"})


def test_the_name_used_in_the_old_readme_is_not_read():
    with pytest.raises(KeyError):
        Settings.from_env(env_file=None, environ={"TICKETING_URL": "http://x:1", "TICKETING_API_TOKEN": "t"})


def test_a_dot_env_file_fills_gaps_and_the_environment_wins(tmp_path):
    f = tmp_path / ".env"
    f.write_text("# a comment\nTICKETING_BASE_URL=http://file:1\nTICKETING_API_TOKEN=from-file\n\nREQUEST_TIMEOUT_SECONDS=2\n")
    s = Settings.from_env(env_file=f, environ={"TICKETING_API_TOKEN": "from-env"})
    assert s.ticketing_base_url == "http://file:1" and s.ticketing_api_token == "from-env" and s.request_timeout == 2.0


def test_every_variable_the_code_reads_is_in_the_example_file():
    example = (APP_DIR / ".env.example").read_text()
    for name in ("TICKETING_BASE_URL", "TICKETING_API_TOKEN", "REQUEST_TIMEOUT_SECONDS", "APP_LOG_FILE"):
        assert f"{name}=" in example
    assert "lab-sandbox-token-not-real" in example  # a placeholder, never a real credential
