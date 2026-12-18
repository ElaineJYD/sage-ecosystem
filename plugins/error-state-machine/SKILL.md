---
name: error-state-machine
description: Generic error-item state machine (open / fixed / postponed) with injectable due-date policy and a SQLite adapter. Use when an application needs to track recurring mistakes and schedule reviews without embedding any judgement logic. Do NOT use for grading, scoring, or deciding whether a review passed or failed.
version: 1.0.0
author: ElaineJYD
tags:
  - error-model
  - spaced-review
  - state-machine
  - sqlite
---

# error-state-machine

A small, dependency-free state machine for "things a learner keeps getting wrong".

It answers one question: *given an item and an outcome someone else already
decided, what is the item's next state and when should it be reviewed again?*

It does **not** judge correctness. Callers pass `pass` / `fail` / `unknown`;
the plugin only applies the transition. This split is deliberate: judgement
rules change per product, the state machine does not.

## Tools

| Tool | Input | Output |
|---|---|---|
| `esm_upsert` | `user_id`, `evidence`, `meta?` | `item_id`, `status` |
| `esm_apply_outcome` | `item_id`, `outcome`, `now?` | `item`, `changed`, `reason` |
| `esm_due` | `user_id`, `now?` | `items[]` |
| `esm_stats` | `user_id` | counts per status |
| `esm_restore` | `item_id`, `target`(`open`/`fixed`) | `item`, `changed`, `reason` |
| `esm_postpone` | `item_id` | `item`, `changed`, `reason` |

## Transitions

| current | event | result |
|---|---|---|
| open | pass | fixed |
| open | fail | open, `retest_count + 1`, due = now + `fail_delay_days` |
| open | unknown | unchanged, no write |
| fixed | fail | open (recurrence), due = now + `recurrence_due_days` |
| fixed | pass / unknown | unchanged, no write |
| postponed | any | unchanged; only `esm_restore` leaves this state |

## Policy is injected, never defaulted

```json
{"fail_delay_days": 3, "recurrence_due_days": 2}
```

Both keys are required. A missing or negative value raises `PolicyError`.
There are no built-in numbers on purpose — scheduling is a product decision.

## Quick start

```bash
python -m esm.server --db /tmp/esm.db --policy examples/policy.example.json
curl -s localhost:8099/tool -d '{"tool":"esm_upsert","args":{"user_id":"u1","evidence":"I am agree with you"}}'
```

Or import it directly:

```python
from esm import Store

store = Store.open("/tmp/esm.db")
item = store.upsert("u1", "I am agree with you")
store.apply_outcome(item["item_id"], "pass", {"fail_delay_days": 3, "recurrence_due_days": 2})
```

## Known limitations

- SQLite only; no migrations beyond `CREATE TABLE IF NOT EXISTS`.
- No multi-process locking strategy; single-writer usage is assumed.
- Duplicate detection is exact-string on `evidence`, not fuzzy matching.
- No historical audit trail: only the current state and `retest_count` are kept.

## Package layout and configuration

`manifest.json` declares `package_type: "plugin"`, one prompt section
(`prompt_sections/guidance.md`) and six tool classes from `tools/esm_tools.py`.
The host instantiates each class without arguments, so two environment
variables are mandatory at mount time:

- `ESM_DB_PATH` — SQLite file that holds the items.
- `ESM_POLICY_FILE` — JSON file with `fail_delay_days` and `recurrence_due_days`.

Neither value has a default; a missing variable raises before anything is read
or written. The HTTP server (`python -m esm.server`) is the offline surface and
is unrelated to the published package entry.

## License

Apache-2.0. See the repository `LICENSE` and `NOTICE`.
