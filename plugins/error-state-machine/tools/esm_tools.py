"""Agentic Hub entry point: the six ESM tools as ``openjiuwen`` Tool classes.

``manifest.json`` points every ``tools`` entry at this file and instantiates the
classes with no arguments, so all configuration comes from the environment:

    ESM_DB_PATH      SQLite file holding the items
    ESM_POLICY_FILE  JSON file with ``fail_delay_days`` / ``recurrence_due_days``

Both are mandatory. A missing variable raises before any state is read or
written, because the schedule is a product decision and this package ships no
default numbers. The standalone HTTP server (``python -m esm.server``) stays the
offline / CLI surface; this module is only the host adapter.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Mapping

from openjiuwen.core.foundation.tool.base import Tool, ToolCard

_SRC = str(Path(__file__).resolve().parents[1] / "src")
_added_src = _SRC not in sys.path
if _added_src:
    sys.path.insert(0, _SRC)
try:
    from esm.server import Plugin  # noqa: E402  (path is set up above)
finally:
    # the host owns the process: leave its import path exactly as we found it
    if _added_src:
        sys.path.remove(_SRC)

DB_ENV = "ESM_DB_PATH"
POLICY_ENV = "ESM_POLICY_FILE"


def _config() -> tuple[str, Mapping[str, Any]]:
    """Read the database path and the injected policy, or fail loudly."""
    missing = [name for name in (DB_ENV, POLICY_ENV) if not os.environ.get(name, "").strip()]
    if missing:
        raise RuntimeError(
            "error-state-machine is not configured: set " + " and ".join(missing)
        )
    with open(os.environ[POLICY_ENV], encoding="utf-8") as handle:
        policy = json.load(handle)
    return os.environ[DB_ENV], policy


class _EsmTool(Tool):
    """Shared plumbing: one connection per call, no judgement logic."""

    tool_name = ""
    tool_description = ""
    tool_schema: Mapping[str, Any] = {}
    tool_idempotent = False

    def __init__(self) -> None:
        super().__init__(
            ToolCard(
                id=self.tool_name,
                name=self.tool_name,
                description=self.tool_description,
                input_params=dict(self.tool_schema),
                parallel_safe=False,
                idempotent=self.tool_idempotent,
            )
        )

    def call(self, plugin: Plugin, args: Mapping[str, Any]) -> Any:
        raise NotImplementedError

    async def invoke(self, inputs: Any, **kwargs: Any) -> dict[str, Any]:
        args = dict(inputs or {})
        db_path, policy = _config()
        plugin = Plugin(db_path, policy)
        try:
            return self.call(plugin, args)
        finally:
            plugin.close()

    async def stream(self, inputs: Any, **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        yield await self.invoke(inputs, **kwargs)


class EsmUpsertTool(_EsmTool):
    tool_name = "esm_upsert"
    tool_description = (
        "Create one error item; repeated calls with the same user and evidence "
        "only refresh metadata. Use the exact sentence fragment as evidence."
    )
    tool_schema = {
        "type": "object",
        "properties": {
            "user_id": {"type": "string", "description": "Owner of the item."},
            "evidence": {"type": "string", "description": "Exact fragment to review later."},
            "meta": {
                "type": "object",
                "description": "Free-form fields; the state machine never reads them.",
            },
        },
        "required": ["user_id", "evidence"],
        "additionalProperties": False,
    }
    tool_idempotent = True

    def call(self, plugin: Plugin, args: Mapping[str, Any]) -> Any:
        return plugin.esm_upsert(args["user_id"], args["evidence"], args.get("meta"))


class EsmApplyOutcomeTool(_EsmTool):
    tool_name = "esm_apply_outcome"
    tool_description = (
        "Apply an outcome you already decided: pass (corrected form produced), "
        "fail (original mistake returned) or unknown (cannot tell; nothing is written)."
    )
    tool_schema = {
        "type": "object",
        "properties": {
            "item_id": {"type": "string"},
            "outcome": {"type": "string", "enum": ["pass", "fail", "unknown"]},
            "now": {"type": "string", "description": "ISO-8601 override, for tests only."},
        },
        "required": ["item_id", "outcome"],
        "additionalProperties": False,
    }

    def call(self, plugin: Plugin, args: Mapping[str, Any]) -> Any:
        return plugin.esm_apply_outcome(args["item_id"], args["outcome"], args.get("now"))


class EsmDueTool(_EsmTool):
    tool_name = "esm_due"
    tool_description = "List open items whose due date has arrived, ordered by due date."
    tool_schema = {
        "type": "object",
        "properties": {
            "user_id": {"type": "string"},
            "now": {"type": "string", "description": "ISO-8601 override, for tests only."},
        },
        "required": ["user_id"],
        "additionalProperties": False,
    }
    tool_idempotent = True

    def call(self, plugin: Plugin, args: Mapping[str, Any]) -> Any:
        return plugin.esm_due(args["user_id"], args.get("now"))


class EsmStatsTool(_EsmTool):
    tool_name = "esm_stats"
    tool_description = "Count items per status (open / fixed / postponed) for one user."
    tool_schema = {
        "type": "object",
        "properties": {"user_id": {"type": "string"}},
        "required": ["user_id"],
        "additionalProperties": False,
    }
    tool_idempotent = True

    def call(self, plugin: Plugin, args: Mapping[str, Any]) -> Any:
        return plugin.esm_stats(args["user_id"])


class EsmRestoreTool(_EsmTool):
    tool_name = "esm_restore"
    tool_description = (
        "Move a postponed item back to open or fixed. Postponed items ignore "
        "outcomes, so this explicit call is the only way out of that state."
    )
    tool_schema = {
        "type": "object",
        "properties": {
            "item_id": {"type": "string"},
            "target": {"type": "string", "enum": ["open", "fixed"]},
        },
        "required": ["item_id", "target"],
        "additionalProperties": False,
    }

    def call(self, plugin: Plugin, args: Mapping[str, Any]) -> Any:
        return plugin.esm_restore(args["item_id"], args["target"])


class EsmPostponeTool(_EsmTool):
    tool_name = "esm_postpone"
    tool_description = (
        "Take an item out of the active review loop without changing its history."
    )
    tool_schema = {
        "type": "object",
        "properties": {"item_id": {"type": "string"}},
        "required": ["item_id"],
        "additionalProperties": False,
    }

    def call(self, plugin: Plugin, args: Mapping[str, Any]) -> Any:
        return plugin.esm_postpone(args["item_id"])


__all__ = [
    "EsmApplyOutcomeTool",
    "EsmDueTool",
    "EsmPostponeTool",
    "EsmRestoreTool",
    "EsmStatsTool",
    "EsmUpsertTool",
]
