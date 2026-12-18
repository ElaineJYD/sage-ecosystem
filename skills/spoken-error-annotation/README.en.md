# spoken-error-annotation

Turn an English transcript into a short list of machine-verifiable error items,
each with locatable evidence and a concrete rewrite. Zero runtime dependencies.

[中文](README.md) | [English](README.en.md)

## Why

Most annotation prompts mix three things: what counts as an error, what the product
cares about most, and how to phrase the correction. This skill keeps only the first
and third, expressed as three objective tests (verifiable / locatable / rewritable),
so the output can be consumed by any downstream error tracker — for example
[`error-state-machine`](../../plugins/error-state-machine).

## Quick start

```bash
python scripts/annotate.py --input examples/input.json --mock
```

```json
{
  "items": [
    {"type": "grammar", "subtype": "verb_form", "evidence": "I am agree",
     "suggestion": "I agree", "confidence": 0.95},
    {"type": "word", "subtype": "collocation", "evidence": "discuss about",
     "suggestion": "discuss", "confidence": 0.9}
  ],
  "metrics": {"words": 15, "wpm": 100}
}
```

## Live mode

```bash
export DASHSCOPE_API_KEY=...        # or OPENAI_API_KEY with --provider openai
python scripts/annotate.py --input examples/input.json
```

Optional: `DASHSCOPE_MODEL` / `OPENAI_MODEL` override the model name.

## Input

```json
{
  "transcript": "...",
  "context": "optional free text",
  "duration_s": 9,
  "config": {"min_words": 6, "max_items": 3, "max_per_type": 1}
}
```

`duration_s` is only used to compute `metrics.wpm`; omit it and `wpm` is `null`.

## Tests

```bash
python -m unittest discover -s tests -v
```

12 cases: 10 handwritten samples, 8 validation edge cases folded into 3 tests, 1 CLI end-to-end.
No network, no credentials.

## Design notes

- Validation runs after generation, so a model that hallucinates an `evidence`
  fragment gets its item dropped instead of polluting the downstream store.
- `unknown`-style cases are represented by an empty `items` array; the skill never
  guesses to look productive.
- Error families are limited to `grammar` and `word` because those can be checked
  from text alone.

## Known limitations

- String-based evidence matching: an ASR mis-transcription can hide a real mistake.
- `--mock` covers a handful of textbook patterns only.
- Malformed model output is rejected, not repaired.
- No pronunciation, intonation, fluency or content evaluation.

## License

Apache-2.0 — see [`LICENSE`](../../LICENSE) and [`NOTICE`](../../NOTICE).
