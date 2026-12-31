"""One JSON line per event, to the terminal and to a file. Every line carries the correlation id."""
from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

_CID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def correlation_id(sent: str | None) -> str:
    """Keep the id the caller sent if it is plain text; otherwise make a new one."""
    return sent if sent and _CID.match(sent) else uuid.uuid4().hex[:12]


class JsonLog:
    def __init__(self, path: Path, service: str = "app", echo: bool = True):
        self.path, self.service, self._lock = Path(path), service, threading.Lock()
        self.echo = echo  # False: write the file only (a command line tool, or a server that talks over its own output)

    def write(self, event: str, **fields) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        line = json.dumps({"ts": stamp, "service": self.service, "event": event, **fields})
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        if self.echo:
            print(line, flush=True)
