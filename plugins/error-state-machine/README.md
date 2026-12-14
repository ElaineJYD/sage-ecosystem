# error-state-machine

Generic `open / fixed / postponed` state machine for recurring-error tracking,
with an injectable due-date policy and a SQLite adapter. Zero runtime
dependencies (standard library only).

## Why

Most "spaced repetition" implementations hard-code both the judgement and the
schedule into one module, which makes them impossible to reuse. This package
keeps only the state machine:

- **Judgement belongs to the caller.** The plugin consumes `pass` / `fail` / `unknown`.
- **Schedule belongs to configuration.** Delays are injected per call.
- **Storage belongs to an adapter.** SQLite here; anything else can implement the same three methods.

## Install

```bash
pip install -e .
```

## Run the standalone server

```bash
python -m esm.server --db /tmp/esm.db --policy examples/policy.example.json
```

```bash
curl -s localhost:8099/tool \
  -H 'Content-Type: application/json' \
  -d '{"tool":"esm_upsert","args":{"user_id":"u1","evidence":"I am agree with you"}}'
```

Full walkthrough: [`examples/run_demo.py`](examples/run_demo.py).

## Tools

`esm_upsert`, `esm_apply_outcome`, `esm_due`, `esm_stats`, `esm_restore`,
`esm_postpone` — see [`SKILL.md`](SKILL.md) for the input/output contract.

## Tests

```bash
python -m unittest discover -s tests -v
```

No network and no credentials are required.

## Design notes

- `meta` is a free-form JSON object; the machine never interprets it.
- `unknown` is a first-class outcome: it never writes, so a "could not decide"
  result cannot silently mark an item as fixed.
- Recurrence is a separate transition with its own delay, so products can treat
  "came back after being fixed" differently from "failed again while open".

## Known limitations

- Single-writer SQLite usage assumed.
- Exact-string uniqueness on `(user_id, evidence)`; no fuzzy dedupe.
- No audit history beyond `retest_count` and timestamps.
- No timezone handling beyond ISO-8601 UTC output.

## License

Apache-2.0 — see [`LICENSE`](../../LICENSE) and [`NOTICE`](../../NOTICE).
