import sqlite3
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from esm.store_sqlite import Store, init_schema  # noqa: E402

POLICY = {"fail_delay_days": 3, "recurrence_due_days": 2}
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.store = Store.open(":memory:")

    def tearDown(self):
        self.store.close()

    def test_schema_can_be_created_without_the_store_class(self):
        conn = sqlite3.connect(":memory:")
        init_schema(conn)
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        self.assertIn("error_item", tables)
        conn.close()

    def test_upsert_is_idempotent_per_user_and_evidence(self):
        first = self.store.upsert("u1", "we are agree", {"type": "grammar"}, now=NOW)
        second = self.store.upsert("u1", "we are agree", {"subtype": "tense"}, now=NOW)
        self.assertEqual(first["item_id"], second["item_id"])
        self.assertEqual(second["meta"], {"type": "grammar", "subtype": "tense"})
        self.assertEqual(len(self.store.list_by_user("u1")), 1)

    def test_same_evidence_for_two_users_is_two_items(self):
        self.store.upsert("u1", "he go home", now=NOW)
        self.store.upsert("u2", "he go home", now=NOW)
        self.assertEqual(len(self.store.list_by_user("u1")), 1)
        self.assertEqual(len(self.store.list_by_user("u2")), 1)

    def test_unknown_outcome_does_not_touch_the_row(self):
        item = self.store.upsert("u1", "he go home", now=NOW)
        before = dict(self.store.get(item["item_id"]))
        result = self.store.apply_outcome(item["item_id"], "unknown", POLICY, NOW)
        self.assertFalse(result["changed"])
        self.assertEqual(self.store.get(item["item_id"]), before)

    def test_stats_counts_each_status(self):
        a = self.store.upsert("u1", "a mistake", now=NOW)
        b = self.store.upsert("u1", "another mistake", now=NOW)
        self.store.apply_outcome(a["item_id"], "pass", POLICY, NOW)
        self.store.postpone(b["item_id"])
        self.assertEqual(self.store.stats("u1"), {"open": 0, "fixed": 1, "postponed": 1})

    def test_restore_brings_postponed_back(self):
        item = self.store.upsert("u1", "a mistake", now=NOW)
        self.store.postpone(item["item_id"])
        result = self.store.restore(item["item_id"], "open", POLICY)
        self.assertTrue(result["changed"])
        self.assertEqual(result["item"]["status"], "open")
        self.assertIsNotNone(result["item"]["next_due_at"])


if __name__ == "__main__":
    unittest.main()
