"""Minimal MCP stdio server exposing the connector's four tools.

The Hub publishes a connector as a local MCP package: ``mcp.json`` points at a
command, and the host speaks JSON-RPC 2.0 over stdin/stdout. This module is that
command. It keeps one event loop alive for the whole session so streaming
sessions survive across calls.

Deliberately small: ``initialize``, ``tools/list``, ``tools/call`` and ``ping``.
No prompts, no resources, no sampling.
"""

from __future__ import annotations

import asyncio
import json
import sys
from typing import Any

from .server import TOOL_SCHEMAS, Connector

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "tencent-asr-streaming"
SERVER_VERSION = "1.0.1"

TOOL_DEFS: list[dict[str, Any]] = [
    {
        "name": "asr_stream_open",
        "description": "Open one streaming ASR session (16 kHz mono 16-bit PCM).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "engine": {"type": "string", "default": "16k_en"},
                "sample_rate": {"type": "integer", "default": 16000},
                "channels": {"type": "integer", "default": 1},
            },
        },
    },
    {
        "name": "asr_stream_push",
        "description": "Push one base64 PCM chunk to an open session.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string"},
                "pcm_b64": {"type": "string"},
            },
            "required": ["session_id", "pcm_b64"],
        },
    },
    {
        "name": "asr_stream_finish",
        "description": "Send the end frame and return the accumulated transcript.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string"},
                "timeout": {"type": "number", "default": 10.0},
            },
            "required": ["session_id"],
        },
    },
    {
        "name": "asr_transcribe_file",
        "description": "Transcribe one 16 kHz mono 16-bit WAV file end to end.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "chunk_ms": {"type": "integer", "default": 100},
            },
            "required": ["path"],
        },
    },
]


class McpServer:
    """Line-delimited JSON-RPC over a pair of text streams."""

    def __init__(self, connector: Any | None = None, stdin: Any = None, stdout: Any = None):
        self.connector = connector or Connector()
        self.stdin = stdin or sys.stdin
        self.stdout = stdout or sys.stdout

    def _write(self, payload: dict[str, Any]) -> None:
        self.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self.stdout.flush()

    async def handle(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method = message.get("method")
        msg_id = message.get("id")
        if method == "notifications/initialized":
            return None
        if method == "initialize":
            return self._ok(
                msg_id,
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                },
            )
        if method == "ping":
            return self._ok(msg_id, {})
        if method == "tools/list":
            return self._ok(msg_id, {"tools": TOOL_DEFS})
        if method == "tools/call":
            params = message.get("params") or {}
            name = params.get("name")
            arguments = params.get("arguments") or {}
            if name not in TOOL_SCHEMAS:
                return self._error(msg_id, -32602, f"unknown tool: {name}")
            try:
                result = await self.connector.dispatch(name, arguments)
            except Exception as exc:  # surfaced to the host, never silently dropped
                return self._ok(
                    msg_id,
                    {
                        "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}],
                        "isError": True,
                    },
                )
            return self._ok(
                msg_id,
                {
                    "content": [
                        {"type": "text", "text": json.dumps(result, ensure_ascii=False)}
                    ],
                    "isError": False,
                },
            )
        return self._error(msg_id, -32601, f"method not found: {method}")

    async def serve(self) -> None:
        while True:
            line = await asyncio.to_thread(self.stdin.readline)
            if not line:
                return
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                self._write(
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
                )
                continue
            response = await self.handle(message)
            if response is not None:
                self._write(response)

    @staticmethod
    def _ok(msg_id: Any, result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    @staticmethod
    def _error(msg_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def main() -> None:
    print(f"[{SERVER_NAME}] mcp stdio server ready", file=sys.stderr, flush=True)
    try:
        asyncio.run(McpServer().serve())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
