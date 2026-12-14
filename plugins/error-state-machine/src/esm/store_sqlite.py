"""SQLite adapter for the error-item state machine.

The schema is deliberately small and business-agnostic: one row per item, a
compound uniqueness rule on ``(user_id, evidence)`` and an ISO-8601 due date.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime
from typing import Any, Mapping

from .machine import (
    apply_outcome,
    is_due,
    parse_iso,
    postpone,
    restore,
    to_iso,
    utcnow,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS error_item (
    item_id       TEXT PRIMARY KEY,
    user_id       TEXT NOT NULL,
    evidence      TEXT NOT NULL,
    status        TEXT NOT NULL,
    retest_count  INTEGER NOT NULL DEFAULT 0,
    next_due_at   TEXT,
    meta          TEXT NOT NULL DEFAULT '{}',
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_error_user_evidence
    ON error_item (user_id, evidence);
"""


class Store:
    """Thin persistence layer; all transition logic stays in :mod:`esm.machine`."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    @classmethod
    def open(cls, path: str) -> "Store":
        return cls(sqlite3.connect(path))

    def close(self) -> None:
        self.conn.close()

    # -- serialization -------------------------------------------------
    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["meta"] = json.loads(item["meta"] or "{}")
        return item

    # -- queries -------------------------------------------------------
    def get(self, item_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM error_item WHERE item_id = ?", (item_id,)
        ).fetchone()
        return self._row_to_item(row) if row else None

    def list_by_user(self, user_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM error_item WHERE user_id = ? ORDER BY created_at",
            (user_id,),
        ).fetchall()
        return [self._row_to_item(row) for row in rows]

    def due(self, user_id: str, now: datetime | None = None) -> list[dict[str, Any]]:
        moment = now or utcnow()
        items = [
            item
            for item in self.list_by_user(user_id)
            if item["status"] == "open"
        ]
        items.sort(key=lambda item: parse_iso(item["next_due_at"]) or moment)
        return [item for item in items if is_due(item, moment)]

    def stats(self, user_id: str) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT status, COUNT(*) AS n FROM error_item WHERE user_id = ? GROUP BY status",
            (user_id,),
        ).fetchall()
        counts = {"open": 0, "fixed": 0, "postponed": 0}
        for row in rows:
            counts[row["status"]] = int(row["n"])
        return counts

    # -- writes --------------------------------------------------------
    def upsert(
        self,
        user_id: str,
        evidence: str,
        meta: Mapping[str, Any] | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Create the item once; later calls only refresh metadata."""
        moment = now or utcnow()
        existing = self.conn.execute(
            "SELECT * FROM error_item WHERE user_id = ? AND evidence = ?",
            (user_id, evidence),
        ).fetchone()
        if existing:
            item = self._row_to_item(existing)
            if meta:
                merged = dict(item["meta"], **dict(meta))
                self.conn.execute(
                    "UPDATE error_item SET meta = ?, updated_at = ? WHERE item_id = ?",
                    (json.dumps(merged, ensure_ascii=False), to_iso(moment), item["item_id"]),
                )
                self.conn.commit()
                item["meta"] = merged
            return item

        item_id = uuid.uuid4().hex
        item = {
            "item_id": item_id,
            "user_id": user_id,
            "evidence": evidence,
            "status": "open",
            "retest_count": 0,
            "next_due_at": to_iso(moment),
            "meta": dict(meta or {}),
            "created_at": to_iso(moment),
            "updated_at": to_iso(moment),
        }
        self.conn.execute(
            "INSERT INTO error_item (item_id, user_id, evidence, status, retest_count,"
            " next_due_at, meta, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                item["item_id"],
                user_id,
                evidence,
                item["status"],
                item["retest_count"],
                item["next_due_at"],
                json.dumps(item["meta"], ensure_ascii=False),
                item["created_at"],
                item["updated_at"],
            ),
        )
        self.conn.commit()
        return item

    def save(self, item: Mapping[str, Any]) -> None:
        self.conn.execute(
            "UPDATE error_item SET status = ?, retest_count = ?, next_due_at = ?,"
            " meta = ?, updated_at = ? WHERE item_id = ?",
            (
                item["status"],
                int(item["retest_count"]),
                item["next_due_at"],
                json.dumps(item.get("meta") or {}, ensure_ascii=False),
                item["updated_at"],
                item["item_id"],
            ),
        )
        self.conn.commit()

    def apply_outcome(
        self,
        item_id: str,
        outcome: str,
        policy: Mapping[str, Any],
        now: datetime | None = None,
    ) -> dict[str, Any]:
        item = self.get(item_id)
        if item is None:
            raise KeyError(item_id)
        updated, changed, reason = apply_outcome(item, outcome, policy, now)
        if changed:
            self.save(updated)
        return {"item": updated, "changed": changed, "reason": reason}

    def restore(self, item_id: str, target: str, policy: Mapping[str, Any]) -> dict[str, Any]:
        item = self.get(item_id)
        if item is None:
            raise KeyError(item_id)
        updated, changed, reason = restore(item, target, policy)
        if changed:
            self.save(updated)
        return {"item": updated, "changed": changed, "reason": reason}

    def postpone(self, item_id: str) -> dict[str, Any]:
        item = self.get(item_id)
        if item is None:
            raise KeyError(item_id)
        updated, changed, reason = postpone(item)
        if changed:
            self.save(updated)
        return {"item": updated, "changed": changed, "reason": reason}


def init_schema(conn: sqlite3.Connection) -> None:
    """Create the schema on a caller-provided connection (used by tests)."""
    conn.executescript(SCHEMA)
    conn.commit()


__all__ = ["Store", "SCHEMA", "init_schema"]
