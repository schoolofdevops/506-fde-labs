"""`python -m mocks.model [port]` starts the model endpoint with recorded answers on 127.0.0.1 (default 8613)."""
import sys

import uvicorn

from .app import app

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8613
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
