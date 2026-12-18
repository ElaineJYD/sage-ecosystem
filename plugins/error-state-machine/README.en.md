# error-state-machine

Generic `open / fixed / postponed` state machine for recurring-error tracking,
with an injectable due-date policy and a SQLite adapter. Zero runtime
dependencies (standard library only).

[中文](README.md) | [English](README.en.md)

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

## Publish form (Agentic Hub plugin)

The package root holds `manifest.json` with `package_type: "plugin"`. It declares
one prompt section and six tool classes from `tools/esm_tools.py`; the host
imports that file and instantiates each class **with no arguments**, so runtime
configuration comes from the environment:

| Variable | Required | Meaning |
|---|---|---|
| `ESM_DB_PATH` | yes | SQLite file holding the items |
| `ESM_POLICY_FILE` | yes | JSON file with `fail_delay_days` / `recurrence_due_days` |

There are no built-in defaults: a missing variable raises before any state is
read or written. Inside `tools/esm_tools.py` each tool opens one connection per
call and closes it afterwards, so the plugin stays safe to mount on a host that
runs tools concurrently.

Layout:

```
manifest.json          package_type / id / prompt_sections / tools / metadata
prompt_sections/       guidance.md — usage hint injected into the host prompt
tools/esm_tools.py     six openjiuwen Tool subclasses (host entry)
src/esm/               state machine, SQLite adapter, standalone HTTP server
examples/              policy sample and a runnable demo
tests/                 layout contract (stdlib) + host adapter contract
```

The standalone HTTP server below stays the offline / CLI surface; it is not the
published entry point.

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
