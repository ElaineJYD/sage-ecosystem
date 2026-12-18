"""Host-adapter contract: every tool class must be no-arg constructible.

``openjiuwen`` belongs to the host, so this suite is skipped when it is absent
(CI). Locally it runs against the same version WorkSwarm ships.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "tools" / "esm_tools.py"
HAVE_HOST = importlib.util.find_spec("openjiuwen") is not None


def _load_adapter():
    spec = importlib.util.spec_from_file_location("esm_tools_under_test", ADAPTER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(HAVE_HOST, "openjiuwen is shipped by the host, not installed in CI")
class ToolsAdapterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.module = _load_adapter()
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.policy_path = base / "policy.json"
        cls.policy_path.write_text(
            json.dumps({"fail_delay_days": 3, "recurrence_due_days": 2}), encoding="utf-8"
        )
        cls.db_path = str(base / "esm.db")
        cls.env = {"ESM_DB_PATH": cls.db_path, "ESM_POLICY_FILE": str(cls.policy_path)}

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def _invoke(self, tool_name: str, args: dict) -> dict:
        tool_cls = {
            "esm_upsert": self.module.EsmUpsertTool,
            "esm_apply_outcome": self.module.EsmApplyOutcomeTool,
            "esm_due": self.module.EsmDueTool,
            "esm_stats": self.module.EsmStatsTool,
            "esm_restore": self.module.EsmRestoreTool,
            "esm_postpone": self.module.EsmPostponeTool,
        }[tool_name]
        with mock.patch.dict(os.environ, self.env, clear=False):
            return asyncio.run(tool_cls().invoke(args))

    def test_cards_are_exposed_without_arguments(self) -> None:
        classes = [
            self.module.EsmUpsertTool,
            self.module.EsmApplyOutcomeTool,
            self.module.EsmDueTool,
            self.module.EsmStatsTool,
            self.module.EsmRestoreTool,
            self.module.EsmPostponeTool,
        ]
        names = set()
        for cls in classes:
            card = cls().card
            names.add(card.name)
            self.assertTrue(card.description)
            self.assertEqual(card.input_params.get("type"), "object")
            self.assertIn("required", card.input_params)
            self.assertFalse(card.parallel_safe)
        self.assertEqual(
            names,
            {
                "esm_upsert",
                "esm_apply_outcome",
                "esm_due",
                "esm_stats",
                "esm_restore",
                "esm_postpone",
            },
        )

    def test_missing_configuration_fails_loudly(self) -> None:
        empty = {"ESM_DB_PATH": "", "ESM_POLICY_FILE": ""}
        with mock.patch.dict(os.environ, empty, clear=False):
            with self.assertRaises(RuntimeError):
                asyncio.run(self.module.EsmStatsTool().invoke({"user_id": "u1"}))

    def test_transitions_round_trip(self) -> None:
        created = self._invoke("esm_upsert", {"user_id": "u1", "evidence": "he go home"})
        self.assertEqual(created["status"], "open")
        item_id = created["item_id"]

        again = self._invoke("esm_upsert", {"user_id": "u1", "evidence": "he go home"})
        self.assertEqual(again["item_id"], item_id)

        failed = self._invoke("esm_apply_outcome", {"item_id": item_id, "outcome": "fail"})
        self.assertTrue(failed["changed"])
        self.assertEqual(failed["item"]["retest_count"], 1)

        unknown = self._invoke("esm_apply_outcome", {"item_id": item_id, "outcome": "unknown"})
        self.assertFalse(unknown["changed"])

        self.assertEqual(self._invoke("esm_stats", {"user_id": "u1"})["open"], 1)

        postponed = self._invoke("esm_postpone", {"item_id": item_id})
        self.assertEqual(postponed["item"]["status"], "postponed")
        self.assertFalse(self._invoke("esm_due", {"user_id": "u1"})["items"])

        restored = self._invoke("esm_restore", {"item_id": item_id, "target": "fixed"})
        self.assertEqual(restored["item"]["status"], "fixed")
        self.assertEqual(self._invoke("esm_stats", {"user_id": "u1"})["fixed"], 1)


if __name__ == "__main__":
    unittest.main()
