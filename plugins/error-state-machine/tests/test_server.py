import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from esm.server import TOOL_SCHEMAS, Plugin  # noqa: E402

POLICY = {"fail_delay_days": 3, "recurrence_due_days": 2}


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.plugin = Plugin(str(Path(self.tmp.name) / "esm.db"), POLICY)

    def tearDown(self):
        self.plugin.close()
        self.tmp.cleanup()

    def test_every_tool_is_reachable_through_dispatch(self):
        created = self.plugin.dispatch("esm_upsert", {"user_id": "u1", "evidence": "he go home"})
        item_id = created["item_id"]
        self.assertEqual(created["status"], "open")

        failed = self.plugin.dispatch("esm_apply_outcome", {"item_id": item_id, "outcome": "fail"})
        self.assertTrue(failed["changed"])
        self.assertEqual(failed["item"]["retest_count"], 1)

        self.assertEqual(len(self.plugin.dispatch("esm_due", {"user_id": "u1"})["items"]), 0)
        self.assertEqual(self.plugin.dispatch("esm_stats", {"user_id": "u1"})["open"], 1)

        postponed = self.plugin.dispatch("esm_postpone", {"item_id": item_id})
        self.assertEqual(postponed["item"]["status"], "postponed")
        restored = self.plugin.dispatch("esm_restore", {"item_id": item_id, "target": "fixed"})
        self.assertEqual(restored["item"]["status"], "fixed")

    def test_schema_covers_the_same_tools(self):
        self.assertEqual(
            set(TOOL_SCHEMAS),
            {"esm_upsert", "esm_apply_outcome", "esm_due", "esm_stats", "esm_restore", "esm_postpone"},
        )

    def test_unknown_tool_is_rejected(self):
        with self.assertRaises(ValueError):
            self.plugin.dispatch("esm_nope", {})


if __name__ == "__main__":
    unittest.main()
