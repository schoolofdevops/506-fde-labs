"""Model endpoint with recorded answers. It stands in for a model provider, so the labs give the same result on
every machine and need no account, no key and no GPU. All data is synthetic.

GET  /health                    {"status": "ok", "recordings": <count>}              no key needed
GET  /_lab/calls                {"completions": <n>}  how many completion requests arrived since this endpoint started
                                (answered or not; module 13 uses it to show that nothing was sent)
POST /v1/chat/completions       the chat completions format: {"model", "messages": [system, user], "metadata": {"task"}}
                                The answer is looked up by a key: the SHA-256 of the task name, a line break and the
                                text of the user message (the payload as canonical JSON). No recording: 404 with the
                                code recording_missing. This endpoint never calls a real model.
POST /_lab/reset                clear any fault
POST /_lab/fault                {"fault": "drop_next_response"} answers the next completion with 500 once;
                                {"fault": "slow_ms:<n>"} waits n milliseconds before each answer; "off" clears both

Every completion call needs `Authorization: Bearer <key>` (a placeholder, see MODEL_API_KEY). The recordings are
JSON files under recordings/. They were written for this course to stand in for a model's answers; they show how
the workflow behaves and say nothing about how good any model is.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

LAB_DIR = Path(__file__).resolve().parent.parent.parent
KEY_DEFAULT = "lab-model-key-not-real"  # a placeholder for the lab, not a credential
_SLOW = re.compile(r"^slow_ms:(\d{1,6})$")


def canonical(payload) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def key_of(task: str, user_text: str) -> str:
    return hashlib.sha256((task + "\n" + user_text).encode("utf-8")).hexdigest()


def load_recordings(folder: Path) -> dict[str, dict]:
    found = {}
    for path in sorted(folder.rglob("*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        found[key_of(rec["task"], canonical(rec["payload"]))] = rec
    return found


def create_app(recordings_dir=None, log_file=None, api_key: str | None = None) -> FastAPI:
    folder = Path(recordings_dir or os.environ.get("MODEL_RECORDINGS_DIR") or LAB_DIR / "recordings")
    recordings = load_recordings(folder)
    api_key = api_key or os.environ.get("MODEL_SANDBOX_KEY", KEY_DEFAULT)
    log_path = Path(log_file or os.environ.get("MODEL_LOG_FILE") or LAB_DIR / "var" / "model.log")
    lock = threading.Lock()
    state = {"drop_next": False, "slow_ms": 0, "completions": 0}
    app = FastAPI(title="Model endpoint with recorded answers (synthetic)")

    def write_log(**fields):
        line = json.dumps({"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), "service": "model", **fields})
        with lock:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        print(line, flush=True)

    @app.get("/health")
    def health():
        return {"status": "ok", "recordings": len(recordings)}

    @app.get("/_lab/calls")
    def calls():
        return {"completions": state["completions"]}

    @app.post("/v1/chat/completions")
    async def complete(request: Request):
        cid = request.headers.get("X-Correlation-ID", "")
        state["completions"] += 1
        if request.headers.get("Authorization") != f"Bearer {api_key}":
            return JSONResponse(status_code=401, content={"error": {"code": "unauthorized", "message": "missing or wrong key"}})
        try:
            body = await request.json()
            task = body["metadata"]["task"]
            user_text = next(m["content"] for m in body["messages"] if m["role"] == "user")
        except (ValueError, KeyError, TypeError, StopIteration):
            return JSONResponse(status_code=400, content={"error": {"code": "invalid_argument", "message": "need metadata.task and a user message"}})
        if state["slow_ms"]:
            await asyncio.sleep(state["slow_ms"] / 1000)
        if state["drop_next"]:
            state["drop_next"] = False
            write_log(event="completion", correlation_id=cid, task=task, status=500)
            return JSONResponse(status_code=500, content={"error": {"code": "internal", "message": "dropped by the lab fault switch"}})
        key = key_of(task, user_text)
        rec = recordings.get(key)
        if rec is None:
            write_log(event="completion", correlation_id=cid, task=task, key=key[:12], status=404)
            return JSONResponse(status_code=404, content={"error": {"code": "recording_missing", "key": key,
                                                                    "message": "there is no recording for this task and payload"}})
        write_log(event="completion", correlation_id=cid, task=task, key=key[:12], status=200)
        tokens_in, tokens_out = rec["prompt_tokens"], rec["completion_tokens"]
        return {"id": f"rec-{key[:12]}", "object": "chat.completion", "model": "recorded",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": rec["output"]}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": tokens_in, "completion_tokens": tokens_out, "total_tokens": tokens_in + tokens_out},
                "lab": {"source": "recording", "key": key, "latency_ms": rec["latency_ms"]}}

    @app.post("/_lab/reset")
    def reset():
        state.update(drop_next=False, slow_ms=0)
        return {"status": "ok"}

    @app.post("/_lab/fault")
    async def fault(request: Request):
        name = (await request.json()).get("fault", "")
        slow = _SLOW.match(name)
        if name == "off":
            state.update(drop_next=False, slow_ms=0)
        elif name == "drop_next_response":
            state["drop_next"] = True
        elif slow:
            state["slow_ms"] = int(slow.group(1))
        else:
            return JSONResponse(status_code=400, content={"error": "unknown fault", "known": ["drop_next_response", "slow_ms:<n>", "off"]})
        return {"status": "ok", "fault": name}

    return app


app = create_app()
