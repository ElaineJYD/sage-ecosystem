# Guidance for the calling agent

This file is a usage hint for an agent that loads the plugin. It contains no
judgement rules: deciding `pass` / `fail` / `unknown` is the calling
application's responsibility.

## When to call `esm_upsert`

After you record a mistake the learner should revisit. Pass the exact sentence
fragment as `evidence`; anything else you want to remember goes into `meta`
(error type, source, timestamp). Repeated calls with the same `evidence` for the
same `user_id` do not create duplicates.

## When to call `esm_apply_outcome`

Only after you have already decided the outcome:

- `pass` — the learner produced the corrected form.
- `fail` — the original mistake appeared again.
- `unknown` — you could not tell, or the attempt was unusable. This is safe:
  it never writes, so it cannot mark an item as fixed by accident.

## When to call `esm_due`

At the start of a review session. It returns only `open` items whose due date
has arrived, ordered by due date.

## When to call `esm_restore`

Only for items that were explicitly postponed and now need to re-enter the
loop. A postponed item ignores outcomes by design.

## Boundaries

- Do not invent due-date values. Read them from your own configuration.
- Do not treat this plugin as a grader; it has no notion of correctness.
- Do not store user identifiers or transcript text in this plugin beyond what
  your own data policy allows.
