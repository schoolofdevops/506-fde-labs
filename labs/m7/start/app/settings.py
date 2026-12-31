"""Configuration. Everything comes from environment variables; app/.env fills in what the environment leaves out.

See .env.example for every name. Values in that file are lab placeholders, not real credentials.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
LAB_DIR = APP_DIR.parent
ENV_FILE = APP_DIR / ".env"


def read_env_file(path: Path | None) -> dict[str, str]:
    values: dict[str, str] = {}
    if path is not None and path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                name, _, value = line.partition("=")
                values[name.strip()] = value.strip()
    return values


@dataclass(frozen=True)
class Settings:
    ticketing_base_url: str
    ticketing_api_token: str
    log_file: Path
    request_timeout: float = 5.0

    @classmethod
    def from_env(cls, env_file: Path | None = ENV_FILE, environ=None) -> "Settings":
        values = {**read_env_file(env_file), **(os.environ if environ is None else environ)}
        log_file = Path(values.get("APP_LOG_FILE", "var/app.log"))
        return cls(
            ticketing_base_url=values["TICKETING_BASE_URL"],
            ticketing_api_token=values["TICKETING_API_TOKEN"],
            log_file=log_file if log_file.is_absolute() else LAB_DIR / log_file,
            request_timeout=float(values.get("REQUEST_TIMEOUT_SECONDS", "5")),
        )
