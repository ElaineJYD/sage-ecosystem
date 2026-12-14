"""Generic error-item state machine.

Boundary (intentional): this module never decides whether a review attempt
passed or failed. The caller supplies an outcome ("pass" / "fail" / "unknown");
the machine only applies the transition and derives the next due date from an
**injected** policy. No business defaults live in code.

State table (public contract):

| current   | event   | result                                                        |
|-----------|---------|---------------------------------------------------------------|
| open      | pass    | fixed                                                         |
| open      | fail    | open, retest_count + 1, due = now + policy.fail_delay_days    |
| open      | unknown | unchanged, no write                                           |
| fixed     | fail    | open (recurrence), due = now + policy.recurrence_due_days      |
| fixed     | pass    | unchanged, no write                                           |
| fixed     | unknown | unchanged, no write                                           |
| postponed | any     | unchanged, no write; only `restore()` may leave this state     |
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

STATUSES = ("open", "fixed", "postponed")
OUTCOMES = ("pass", "fail", "unknown")
POLICY_KEYS = ("fail_delay_days", "recurrence_due_days")


class PolicyError(ValueError):
    """Raised when the injected policy is missing or malformed."""


def require_policy(policy: Mapping[str, Any] | None) -> Mapping[str, Any]:
    """Validate an injected policy. There are no built-in fallbacks on purpose."""
    if not isinstance(policy, Mapping):
        raise PolicyError("policy must be a mapping")
    missing = [key for key in POLICY_KEYS if key not in policy]
    if missing:
        raise PolicyError("policy missing keys: " + ", ".join(missing))
    for key in POLICY_KEYS:
        value = policy[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise PolicyError(f"policy.{key} must be a non-negative number")
    return policy


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def parse_iso(text: str | None) -> datetime | None:
    if not text:
        return None
    parsed = datetime.fromisoformat(text)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def apply_outcome(
    item: Mapping[str, Any],
    outcome: str,
    policy: Mapping[str, Any],
    now: datetime | None = None,
) -> tuple[dict[str, Any], bool, str]:
    """Apply one review outcome.

    Returns ``(item, changed, reason)``. ``changed`` is False for no-op cases,
    which tells the caller not to write the row back.
    """
    require_policy(policy)
    if outcome not in OUTCOMES:
        raise PolicyError(f"unknown outcome: {outcome!r}")
    now = now or utcnow()
    status = item["status"]
    if status not in STATUSES:
        raise PolicyError(f"unknown status: {status!r}")

    if status == "postponed":
        return dict(item), False, "postponed items only change through explicit restore"

    if status == "fixed":
        if outcome != "fail":
            return dict(item), False, "fixed item unchanged"
        due = now + timedelta(days=float(policy["recurrence_due_days"]))
        return (
            dict(item, status="open", next_due_at=to_iso(due), updated_at=to_iso(now)),
            True,
            "recurrence reopened",
        )

    if outcome == "fail":
        due = now + timedelta(days=float(policy["fail_delay_days"]))
        return (
            dict(
                item,
                retest_count=int(item.get("retest_count", 0)) + 1,
                next_due_at=to_iso(due),
                updated_at=to_iso(now),
            ),
            True,
            "fail rescheduled",
        )
    if outcome == "pass":
        return (
            dict(
                item,
                status="fixed",
                next_due_at=None,
                updated_at=to_iso(now),
            ),
            True,
            "passed",
        )
    return dict(item), False, "unknown outcome ignored"


def restore(
    item: Mapping[str, Any],
    target: str,
    policy: Mapping[str, Any],
    now: datetime | None = None,
) -> tuple[dict[str, Any], bool, str]:
    """Explicitly move a postponed item back to ``open`` or ``fixed``."""
    require_policy(policy)
    if target not in ("open", "fixed"):
        raise PolicyError("restore target must be 'open' or 'fixed'")
    if item["status"] != "postponed":
        raise PolicyError("only postponed items can be restored")
    now = now or utcnow()
    if target == "open":
        due = now + timedelta(days=float(policy["fail_delay_days"]))
        return (
            dict(item, status="open", next_due_at=to_iso(due), updated_at=to_iso(now)),
            True,
            "restored to open",
        )
    return (
        dict(item, status="fixed", next_due_at=None, updated_at=to_iso(now)),
        True,
        "restored to fixed",
    )


def postpone(item: Mapping[str, Any], now: datetime | None = None) -> tuple[dict[str, Any], bool, str]:
    """Move an item out of the active loop without changing its history."""
    if item["status"] == "postponed":
        return dict(item), False, "already postponed"
    now = now or utcnow()
    return (
        dict(item, status="postponed", next_due_at=None, updated_at=to_iso(now)),
        True,
        "postponed",
    )


def is_due(item: Mapping[str, Any], now: datetime | None = None) -> bool:
    if item["status"] != "open":
        return False
    due = parse_iso(item.get("next_due_at"))
    if due is None:
        return True
    return due <= (now or utcnow())
