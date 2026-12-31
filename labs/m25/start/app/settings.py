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


def is_on(value: str) -> bool:
    """A switch is on only when it says so. Anything else, including a typing mistake, is off."""
    return value.strip().lower() in ("on", "true", "1", "yes")


@dataclass(frozen=True)
class Settings:
    ticketing_base_url: str
    ticketing_api_token: str
    log_file: Path
    request_timeout: float = 5.0
    # The connector (module 8). Every limit lives here, so a change is one edit and one review.
    db_dsn: str = "postgresql://lab:lab@127.0.0.1:5460/fde"  # synthetic local lab value, not a real credential
    page_size: int = 25            # tickets asked for per page; the ticketing API allows at most 50
    max_pages: int = 100           # stop a run that keeps getting a next page (a loop on the other side)
    max_retries: int = 3           # retries after the first try, so at most 4 calls for one page
    retry_backoff_seconds: float = 0.5   # wait before a retry when the answer has no Retry-After
    retry_wait_cap_seconds: float = 10.0  # never wait longer than this, whatever Retry-After says
    # The model (module 10). The lab endpoint on 8613 answers from recordings; the key is a placeholder.
    model_base_url: str = "http://127.0.0.1:8613/v1"
    model_api_key: str = "lab-model-key-not-real"
    model_name: str = "recorded"
    model_timeout: float = 20.0
    model_allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost")  # MODEL_ALLOWED_HOSTS: where a model call may go (module 13)
    generation_enabled: bool = True      # GENERATION_ENABLED: off means no classification and no draft
    external_model_calls: bool = True    # EXTERNAL_MODEL_CALLS: off means nothing is sent to a model endpoint
    # The note action (module 11).
    approval_ttl_seconds: int = 900      # APPROVAL_TTL_SECONDS: how long an approval can be used after it is asked for
    # The staged release (module 15).
    release_control: bool = False        # RELEASE_CONTROL: on means the stage in app.release_state decides who is shown the assist
    # Tracing (module 16).
    trace_file: Path | None = None       # TRACE_FILE: where spans are written; None means no spans. from_env turns it on at var/traces.jsonl
    # Incident response (module 17).
    stale_copy_limit_minutes: int | None = None  # STALE_COPY_LIMIT_MINUTES: a draft is offered only from a copy at most this old; None means no check. from_env: 60, or off
    health_checks_data: bool = False     # HEALTH_CHECKS_DATA: on means /health also asks how old the oldest saved copy is
    # Pilot adoption (module 18).
    assist_placement: str = "after_note"  # ASSIST_PLACEMENT: where the assist sits on the ticket page, after_note (as it was) or before_note

    @classmethod
    def from_env(cls, env_file: Path | None = ENV_FILE, environ=None) -> "Settings":
        values = {**read_env_file(env_file), **(os.environ if environ is None else environ)}
        log_file = Path(values.get("APP_LOG_FILE", "var/app.log"))
        trace_name = values.get("TRACE_FILE", "var/traces.jsonl")
        trace_file = None if trace_name.strip().lower() == "off" else (Path(trace_name) if Path(trace_name).is_absolute() else LAB_DIR / trace_name)
        stale_name = values.get("STALE_COPY_LIMIT_MINUTES", "60").strip().lower()
        return cls(
            ticketing_base_url=values["TICKETING_BASE_URL"],
            ticketing_api_token=values["TICKETING_API_TOKEN"],
            log_file=log_file if log_file.is_absolute() else LAB_DIR / log_file,
            request_timeout=float(values.get("REQUEST_TIMEOUT_SECONDS", "5")),
            db_dsn=values.get("APP_DB_DSN", cls.db_dsn),
            page_size=int(values.get("SYNC_PAGE_SIZE", cls.page_size)),
            model_base_url=values.get("MODEL_BASE_URL", cls.model_base_url),
            model_api_key=values.get("MODEL_API_KEY", cls.model_api_key),
            model_name=values.get("MODEL_NAME", cls.model_name),
            model_timeout=float(values.get("MODEL_TIMEOUT_SECONDS", cls.model_timeout)),
            model_allowed_hosts=tuple(h.strip() for h in values["MODEL_ALLOWED_HOSTS"].split(",") if h.strip()) if "MODEL_ALLOWED_HOSTS" in values else cls.model_allowed_hosts,
            generation_enabled=is_on(values.get("GENERATION_ENABLED", "on")),
            external_model_calls=is_on(values.get("EXTERNAL_MODEL_CALLS", "on")),
            approval_ttl_seconds=int(values.get("APPROVAL_TTL_SECONDS", cls.approval_ttl_seconds)),
            release_control=is_on(values.get("RELEASE_CONTROL", "off")),
            trace_file=trace_file,
            stale_copy_limit_minutes=None if stale_name == "off" else int(stale_name),
            health_checks_data=is_on(values.get("HEALTH_CHECKS_DATA", "off")),
            assist_placement=values.get("ASSIST_PLACEMENT", cls.assist_placement).strip().lower(),
        )
