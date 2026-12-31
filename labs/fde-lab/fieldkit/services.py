"""The mock services and their ports (SPINE-CONTRACT section 5). Port overrides are for tests."""
from __future__ import annotations

import json
import os
import re
import socket
import urllib.error
import urllib.request

from .errors import UsageError

PORTS = {"app": 8600, "ticketing": 8610, "carrier": 8611, "erp": 8612, "model": 8613, "postgres": 5460}
FAULT_NAMES = ("rate_limit", "stale_cache", "schema_change", "duplicate_events", "drop_next_response", "off")
_SLOW = re.compile(r"^slow_ms:(\d{1,6})$")


def port_of(service: str) -> int:
    for item in filter(None, os.environ.get("FDE_PORT_OVERRIDES", "").split(",")):
        name, _, port = item.partition("=")
        if name.strip() == service and port.strip().isdigit():
            return int(port)
    if service not in PORTS:
        raise UsageError(f"unknown service {service!r} (known: {', '.join(PORTS)})")
    return PORTS[service]


def reachable(service: str, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port_of(service)), timeout=timeout):
            return True
    except OSError:
        return False


def valid_fault(name: str) -> bool:
    return name in FAULT_NAMES or bool(_SLOW.match(name))


def send_fault(service: str, name: str) -> tuple[str, str]:
    """Return ("ok"|"rejected"|"down", detail). Never raises for a network problem."""
    if service == "postgres":
        raise UsageError("postgres has no fault switch; faults go to the mock services")
    if not valid_fault(name):
        raise UsageError(f"unknown fault {name!r} (use one of: {', '.join(FAULT_NAMES)}, slow_ms:<n>)")
    url = f"http://127.0.0.1:{port_of(service)}/_lab/fault"
    req = urllib.request.Request(url, data=json.dumps({"fault": name}).encode(), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=3):
            return "ok", url
    except urllib.error.HTTPError as e:
        return "rejected", f"{url} answered {e.code}"
    except OSError as e:
        return "down", f"{url} is not reachable ({getattr(e, 'reason', e)})"
