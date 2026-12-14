"""End-to-end walkthrough of the plugin using an in-memory database.

Run from the repository root:

    python plugins/error-state-machine/examples/run_demo.py
"""

import json
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from esm import Store, utcnow  # noqa: E402

POLICY = json.loads(
    (Path(__file__).resolve().parent / "policy.example.json").read_text(encoding="utf-8")
)


def main() -> None:
    store = Store.open(":memory:")
    now = utcnow()

    first = store.upsert("learner-1", "I am agree with you", {"type": "grammar"})
    second = store.upsert("learner-1", "he go to office", {"type": "grammar"})
    print("created:", first["item_id"], second["item_id"])

    # A caller already decided this one failed.
    print("fail ->", store.apply_outcome(first["item_id"], "fail", POLICY, now))
    print("due today:", [item["evidence"] for item in store.due("learner-1", now)])
    print(
        "due in 3 days:",
        [item["evidence"] for item in store.due("learner-1", now + timedelta(days=3))],
    )

    # The other one is correct now.
    print("pass ->", store.apply_outcome(second["item_id"], "pass", POLICY, now))
    print("stats:", store.stats("learner-1"))

    # An undecidable attempt must not change anything.
    print("unknown ->", store.apply_outcome(second["item_id"], "unknown", POLICY, now))

    store.close()


if __name__ == "__main__":
    main()
