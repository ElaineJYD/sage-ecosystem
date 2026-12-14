import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from esm.machine import is_due  # noqa: E402
from esm.store_sqlite import Store  # noqa: E402

POLICY = {"fail_delay_days": 3, "recurrence_due_days": 2}
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


class DueTests(unittest.TestCase):
    def setUp(self):
        self.store = Store.open(":memory:")
        item = self.store.upsert("u1", "I am agree with you", now=NOW)
        self.item_id = item["item_id"]

    def tearDown(self):
        self.store.close()

    def test_new_item_is_due_immediately(self):
        due = self.store.due("u1", NOW)
        self.assertEqual([row["item_id"] for row in due], [self.item_id])

    def test_fail_delays_by_policy(self):
        self.store.apply_outcome(self.item_id, "fail", POLICY, NOW)
        self.assertEqual(self.store.due("u1", NOW + timedelta(days=1)), [])
        self.assertEqual(
            len(self.store.due("u1", NOW + timedelta(days=3))), 1
        )

    def test_fixed_item_never_due(self):
        self.store.apply_outcome(self.item_id, "pass", POLICY, NOW)
        self.assertEqual(self.store.due("u1", NOW + timedelta(days=30)), [])

    def test_recurrence_uses_its_own_delay(self):
        self.store.apply_outcome(self.item_id, "pass", POLICY, NOW)
        self.store.apply_outcome(self.item_id, "fail", POLICY, NOW)
        self.assertEqual(self.store.due("u1", NOW + timedelta(days=1)), [])
        self.assertEqual(len(self.store.due("u1", NOW + timedelta(days=2))), 1)

    def test_is_due_ignores_non_open(self):
        self.assertFalse(is_due({"status": "fixed", "next_due_at": None}, NOW))
        self.assertFalse(is_due({"status": "postponed", "next_due_at": None}, NOW))


if __name__ == "__main__":
    unittest.main()
