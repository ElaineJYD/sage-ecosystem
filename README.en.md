# sage-ecosystem

[中文](README.md) | [English](README.en.md)

Generic ecosystem assets for [openJiuwen](https://openjiuwen.com/) — usable from
WorkSwarm and publishable to Agentic Hub.

| Asset | Type on Hub | Purpose |
|---|---|---|
| `connectors/tencent-asr-streaming` | Connector | Turn Tencent Cloud real-time streaming ASR into an agent-callable connector: request signing, WS framing, 16 kHz PCM, sentence segmentation, 4008 reconnect, one-shot file transcription |
| `skills/spoken-error-annotation` | Skill | Annotate spoken-English errors from a transcript with a generic rubric and a strict JSON contract |
| `plugins/error-state-machine` | Plugin | Generic `open / fixed / postponed` state machine with injectable due-date policy and a SQLite adapter |

## Status

| Asset | State |
|---|---|
| `plugins/error-state-machine` | available — 23 offline tests |
| `skills/spoken-error-annotation` | available — 12 offline tests |
| `connectors/tencent-asr-streaming` | available — 28 offline tests |

Each asset ships with offline tests, synthetic examples and no network dependency.

## What this repository is — and is not

- It is a set of **generic, self-contained reference assets**. Each one is standalone,
  offline-testable, and free of business policy.
- It is **not** the production implementation of any commercial product. The assets are
  generalized equivalents: same class of mechanism, different content. Scenario data,
  question banks, scoring weights, grading thresholds, tuned prompts and user data are
  deliberately excluded.
- It contains **no** user data, transcripts, learner error records or credentials.

## Usage

Per-asset instructions live in each `README.md` / `SKILL.md`. CI runs only offline
checks; anything requiring a real API key is opt-in and executed locally.

## License

Apache-2.0 (see [LICENSE](LICENSE)). Brand names and data are not licensed — see
[NOTICE](NOTICE).
