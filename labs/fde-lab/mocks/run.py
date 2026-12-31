"""`python -m mocks.run <service> [<service> ...]` starts several lab services in one terminal. Ctrl+C stops them all.

Services: ticketing (8610), carrier (8611), erp (8612), model (8613).
"""
import asyncio
import importlib
import sys

import uvicorn

PORTS = {"ticketing": 8610, "carrier": 8611, "erp": 8612, "model": 8613}


async def main(names: list[str]) -> None:
    servers = []
    for name in names:
        app = importlib.import_module(f"mocks.{name}.app").app
        servers.append(uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORTS[name], log_level="warning")))
        print(f"{name} on http://127.0.0.1:{PORTS[name]}", flush=True)
    await asyncio.gather(*(s.serve() for s in servers))


if __name__ == "__main__":
    wanted = sys.argv[1:]
    if not wanted or any(n not in PORTS for n in wanted):
        print("usage: python -m mocks.run <service> [<service> ...]   services: " + ", ".join(PORTS), file=sys.stderr)
        sys.exit(2)
    try:
        asyncio.run(main(wanted))
    except KeyboardInterrupt:
        pass
