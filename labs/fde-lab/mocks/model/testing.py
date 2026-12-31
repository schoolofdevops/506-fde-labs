"""Run the model endpoint on a free port inside the current process (used by tests)."""
from __future__ import annotations

import socket
import threading
import time
from contextlib import contextmanager

import uvicorn

from .app import create_app


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def running_mock(recordings_dir=None, log_file=None):
    """Yield the base URL (ending in /v1) of a fresh endpoint. Its log lines go to `log_file` when given."""
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(recordings_dir=recordings_dir, log_file=log_file), host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started:
        if time.time() > deadline:
            raise RuntimeError("the model endpoint did not start")
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}/v1"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
