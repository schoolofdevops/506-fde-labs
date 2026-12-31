"""The connector's log: the same JSON lines as the rest of the app, written to the log file only.

JsonLog also prints every line, which would bury the report the operator wants to read. The lines still carry the
run id as correlation_id, so `grep <run id> var/app.log` finds everything one run did.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from ..logs import JsonLog


class FileLog(JsonLog):
    def write(self, event: str, **fields) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        line = json.dumps({"ts": stamp, "service": self.service, "event": event, **fields})
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
