"""Tool surface for the Tencent real-time ASR connector.

Four tools: ``asr_stream_open``, ``asr_stream_push``, ``asr_stream_finish`` and
``asr_transcribe_file``. Credentials are read from the environment at call time
(never at import), so the module can be imported without secrets.

Run standalone:

    python -m tencent_asr_connector.server --port 8098

then POST JSON ``{"tool": "asr_transcribe_file", "args": {"path": "examples/demo.wav"}}``
to ``http://127.0.0.1:8098/tool``.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Mapping

from .audio import pcm_chunks, read_wav
from .client import StreamSession

TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "asr_stream_open": {
        "description": "Open one streaming ASR session.",
        "input": {"engine": "string (optional)", "sample_rate": "16000", "channels": "1"},
        "output": {"session_id": "string"},
    },
    "asr_stream_push": {
        "description": "Push one PCM chunk (base64, 16-bit mono 16 kHz).",
        "input": {"session_id": "string", "pcm_b64": "string"},
        "output": {"queued": "bool"},
    },
    "asr_stream_finish": {
        "description": "Send the end frame and return the accumulated transcript.",
        "input": {"session_id": "string", "timeout": "seconds (optional)"},
        "output": {"text": "string"},
    },
    "asr_transcribe_file": {
        "description": "Transcribe one 16-bit mono 16 kHz WAV file end to end.",
        "input": {"path": "string", "chunk_ms": "int (optional)"},
        "output": {"text": "string", "sample_rate": "int", "bytes": "int"},
    },
}


class Connector:
    def __init__(self, connect=None):
        self._connect = connect
        self._sessions: dict[str, StreamSession] = {}

    @staticmethod
    def _credentials() -> tuple[str, str, str]:
        keys = ("TENCENT_APPID", "TENCENT_SECRET_ID", "TENCENT_SECRET_KEY")
        values = [(os.environ.get(key) or "").strip() for key in keys]
        missing = [key for key, value in zip(keys, values) if not value]
        if missing:
            raise RuntimeError("Tencent ASR is not configured: " + ", ".join(missing))
        return values[0], values[1], values[2]

    async def asr_stream_open(
        self, engine: str = "16k_en", sample_rate: int = 16000, channels: int = 1
    ) -> dict[str, str]:
        if int(sample_rate) != 16000 or int(channels) != 1:
            raise ValueError("only 16000 Hz mono input is supported")
        appid, secret_id, secret_key = self._credentials()
        session = StreamSession(
            appid=appid,
            secret_id=secret_id,
            secret_key=secret_key,
            engine_model_type=engine,
            connect=self._connect,
        )
        await session.open()
        session_id = uuid.uuid4().hex
        self._sessions[session_id] = session
        return {"session_id": session_id}

    async def asr_stream_push(self, session_id: str, pcm_b64: str) -> dict[str, bool]:
        session = self._sessions.get(session_id)
        if session is None:
            raise KeyError(session_id)
        await session.push(base64.b64decode(pcm_b64))
        return {"queued": True}

    async def asr_stream_finish(self, session_id: str, timeout: float = 10.0) -> dict[str, str]:
        session = self._sessions.pop(session_id, None)
        if session is None:
            raise KeyError(session_id)
        try:
            return {"text": await session.finish(timeout=timeout)}
        finally:
            await session.close()

    async def asr_transcribe_file(self, path: str, chunk_ms: int = 100) -> dict[str, Any]:
        sample_rate, _channels, pcm = read_wav(path)
        opened = await self.asr_stream_open(sample_rate=sample_rate)
        session_id = opened["session_id"]
        session = self._sessions[session_id]
        for chunk in pcm_chunks(pcm, sample_rate, chunk_ms):
            await session.push(chunk)
        text = (await self.asr_stream_finish(session_id))["text"]
        return {"text": text, "sample_rate": sample_rate, "bytes": len(pcm)}

    async def dispatch(self, tool: str, args: Mapping[str, Any]) -> Any:
        handler = getattr(self, tool, None)
        if handler is None or tool not in TOOL_SCHEMAS:
            raise ValueError(f"unknown tool: {tool}")
        return await handler(**dict(args))


def make_handler(connector: Connector):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802 - stdlib naming
            if self.path.rstrip("/") != "/tool":
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length") or 0)
            try:
                payload = json.loads(self.rfile.read(length) or b"{}")
                result = asyncio.run(
                    connector.dispatch(payload["tool"], payload.get("args") or {})
                )
                body = json.dumps({"ok": True, "result": result}, ensure_ascii=False).encode()
                status = 200
            except Exception as exc:
                body = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode()
                status = 400
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            return

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="Tencent ASR connector server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8098)
    options = parser.parse_args()
    server = HTTPServer((options.host, options.port), make_handler(Connector()))
    print(f"asr connector listening on http://{options.host}:{options.port}/tool", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
