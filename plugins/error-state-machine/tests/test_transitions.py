import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from esm.machine import PolicyError, apply_outcome, restore  # noqa: E402

POLICY = {"fail_delay_days": 3, "recurrence_due_days": 2}
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def item(status="open", retest_count=0):
    return {
        "item_id": "i1",
        "user_id": "u1",
        "evidence": "I am agree with you",
        "status": status,
        "retest_count": retest_count,
        "next_due_at": "2026-01-01T00:00:00+00:00",
        "meta": {},
        "created_at": "2026-01-01T00:00:00+00:00",
        "updated_at": "2026-01-01T00:00:00+00:00",
    }


class TransitionTests(unittest.TestCase):
    def test_open_pass_becomes_fixed(self):
        updated, changed, reason = apply_outcome(item(), "pass", POLICY, NOW)
        self.assertTrue(changed)
        self.assertEqual(updated["status"], "fixed")
        self.assertIsNone(updated["next_due_at"])
        self.assertEqual(reason, "passed")

    def test_open_fail_reschedules_and_counts(self):
        updated, changed, _ = apply_outcome(item(retest_count=1), "fail", POLICY, NOW)
        self.assertTrue(changed)
        self.assertEqual(updated["status"], "open")
        self.assertEqual(updated["retest_count"], 2)
        self.assertEqual(updated["next_due_at"], (NOW + timedelta(days=3)).isoformat())

    def test_open_unknown_writes_nothing(self):
        current = item()
        updated, changed, _ = apply_outcome(current, "unknown", POLICY, NOW)
        self.assertFalse(changed)
        self.assertEqual(updated, current)

    def test_fixed_fail_reopens_as_recurrence(self):
        updated, changed, reason = apply_outcome(item(status="fixed"), "fail", POLICY, NOW)
        self.assertTrue(changed)
        self.assertEqual(updated["status"], "open")
        self.assertEqual(updated["next_due_at"], (NOW + timedelta(days=2)).isoformat())
        self.assertEqual(reason, "recurrence reopened")

    def test_fixed_pass_is_noop(self):
        current = item(status="fixed")
        updated, changed, _ = apply_outcome(current, "pass", POLICY, NOW)
        self.assertFalse(changed)
        self.assertEqual(updated, current)

    def test_postponed_is_inert_for_outcomes(self):
        current = item(status="postponed")
        for outcome in ("pass", "fail", "unknown"):
            updated, changed, _ = apply_outcome(current, outcome, POLICY, NOW)
            self.assertFalse(changed)
            self.assertEqual(updated["status"], "postponed")

    def test_restore_only_from_postponed(self):
        updated, changed, _ = restore(item(status="postponed"), "fixed", POLICY, NOW)
        self.assertTrue(changed)
        self.assertEqual(updated["status"], "fixed")
        self.assertIsNone(updated["next_due_at"])
        with self.assertRaises(PolicyError):
            restore(item(), "open", POLICY, NOW)

    def test_policy_is_required(self):
        for bad in (None, {}, {"fail_delay_days": 3}, {"fail_delay_days": 3, "recurrence_due_days": -1}):
            with self.assertRaises(PolicyError):
                apply_outcome(item(), "fail", bad, NOW)

    def test_unknown_outcome_rejected(self):
        with self.assertRaises(PolicyError):
            apply_outcome(item(), "maybe", POLICY, NOW)


if __name__ == "__main__":
    unittest.main()
