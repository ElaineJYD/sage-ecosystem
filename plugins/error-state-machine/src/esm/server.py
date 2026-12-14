"""Tool surface for the error-state-machine plugin.

Five tools are exposed: ``esm_upsert``, ``esm_apply_outcome``, ``esm_due``,
``esm_stats`` and ``esm_restore`` (the last one exists because a postponed item
may only leave that state through an explicit call). All of them are thin
wrappers around :mod:`esm.store_sqlite` and :mod:`esm.machine`.

Run standalone (stdlib only):

    python -m esm.server --db /tmp/esm.db --policy examples/policy.example.json

then POST JSON ``{"tool": "esm_stats", "args": {"user_id": "u1"}}`` to
``http://127.0.0.1:8099/tool``.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Mapping

from .machine import parse_iso, require_policy, utcnow
from .store_sqlite import Store

TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "esm_upsert": {
        "description": "Create an item once; repeated calls only refresh metadata.",
        "input": {"user_id": "string", "evidence": "string", "meta": "object (optional)"},
        "output": {"item_id": "string", "status": "open|fixed|postponed"},
    },
    "esm_apply_outcome": {
        "description": "Apply a caller-decided outcome; the plugin never judges it.",
        "input": {
            "item_id": "string",
            "outcome": "pass|fail|unknown",
            "now": "ISO-8601 (optional, for tests)",
        },
        "output": {"item": "object", "changed": "bool", "reason": "string"},
    },
    "esm_due": {
        "description": "List open items whose due date has arrived.",
        "input": {"user_id": "string", "now": "ISO-8601 (optional)"},
        "output": {"items": "array"},
    },
    "esm_stats": {
        "description": "Count items per status for one user.",
        "input": {"user_id": "string"},
        "output": {"open": "int", "fixed": "int", "postponed": "int"},
    },
    "esm_restore": {
        "description": "Move a postponed item back to open or fixed.",
        "input": {"item_id": "string", "target": "open|fixed"},
        "output": {"item": "object", "changed": "bool", "reason": "string"},
    },
    "esm_postpone": {
        "description": "Take an item out of the active loop without changing its history.",
        "input": {"item_id": "string"},
        "output": {"item": "object", "changed": "bool", "reason": "string"},
    },
}


class Plugin:
    def __init__(self, db_path: str, policy: Mapping[str, Any]):
        self.policy = require_policy(policy)
        self.store = Store.open(db_path)

    def close(self) -> None:
        self.store.close()

    @staticmethod
    def _now(value: str | None) -> datetime | None:
        return parse_iso(value) if value else None

    def esm_upsert(self, user_id: str, evidence: str, meta: Mapping[str, Any] | None = None):
        item = self.store.upsert(user_id, evidence, meta)
        return {"item_id": item["item_id"], "status": item["status"]}

    def esm_apply_outcome(self, item_id: str, outcome: str, now: str | None = None):
        return self.store.apply_outcome(item_id, outcome, self.policy, self._now(now))

    def esm_due(self, user_id: str, now: str | None = None):
        moment = self._now(now) or utcnow()
        return {"items": self.store.due(user_id, moment)}

    def esm_stats(self, user_id: str):
        return self.store.stats(user_id)

    def esm_restore(self, item_id: str, target: str):
        return self.store.restore(item_id, target, self.policy)

    def esm_postpone(self, item_id: str):
        return self.store.postpone(item_id)

    def dispatch(self, tool: str, args: Mapping[str, Any]) -> Any:
        handler = getattr(self, tool, None)
        if handler is None or tool not in TOOL_SCHEMAS:
            raise ValueError(f"unknown tool: {tool}")
        return handler(**dict(args))


def make_handler(plugin: Plugin):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802 - stdlib naming
            if self.path.rstrip("/") != "/tool":
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length") or 0)
            try:
                payload = json.loads(self.rfile.read(length) or b"{}")
                result = plugin.dispatch(payload["tool"], payload.get("args") or {})
                body = json.dumps({"ok": True, "result": result}, ensure_ascii=False).encode()
                status = 200
            except Exception as exc:  # surfaced to the caller as JSON
                body = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode()
                status = 400
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):  # keep the demo output quiet
            return

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="error-state-machine plugin server")
    parser.add_argument("--db", required=True, help="SQLite file path")
    parser.add_argument("--policy", required=True, help="JSON policy file")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8099)
    options = parser.parse_args()

    with open(options.policy, encoding="utf-8") as handle:
        policy = json.load(handle)
    plugin = Plugin(options.db, policy)
    server = HTTPServer((options.host, options.port), make_handler(plugin))
    print(f"esm plugin listening on http://{options.host}:{options.port}/tool", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        plugin.close()


if __name__ == "__main__":
    main()
