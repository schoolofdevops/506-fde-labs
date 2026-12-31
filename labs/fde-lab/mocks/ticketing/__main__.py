"""`python -m mocks.ticketing [port]` starts the mock ticketing API on 127.0.0.1 (default 8610)."""
import sys

import uvicorn

from .app import app

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8610
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
