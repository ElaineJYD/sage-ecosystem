---
name: spoken-error-annotation
description: Annotate spoken-English errors from a transcript using an objective, verifiable rubric and a strict JSON contract. Use when an application needs machine-checkable grammar and word-choice feedback with locatable evidence and concrete rewrites. Do NOT use for pronunciation, intonation, fluency scoring, content grading, or rewriting whole sentences.
version: 1.0.0
author: ElaineJYD
tags:
  - spoken-english
  - annotation
  - error-model
  - asr
---

# spoken-error-annotation

Turns a transcript into a short list of verifiable error items:

```json
{
  "items": [
    {"type": "grammar", "subtype": "verb_form", "evidence": "I am agree",
     "suggestion": "I agree", "confidence": 0.95}
  ],
  "metrics": {"words": 15, "wpm": 100}
}
```

## Method

An item is reported only if it passes three tests, in this order:

1. **Machine-verifiable** — form-level grammar / word choice only; no style, tone,
   accent, fluency or content opinions.
2. **Locatable** — `evidence` is a verbatim fragment of the transcript (case,
   whitespace, apostrophes and punctuation may differ). If it cannot be located,
   it is not reported.
3. **Rewritable** — `suggestion` is the corrected form of the same fragment, not a
   description and not a full-sentence rewrite.

The full rubric is in [`references/rubric.md`](references/rubric.md). It deliberately
does **not** impose a private category priority list: ordering comes from the caller's
own policy, not from this skill.

## Modes

| Mode | Use |
|---|---|
| `--mock` | Deterministic rule table, no network; used by tests and demos |
| live | Any OpenAI-compatible endpoint (`dashscope` or `openai`) |

```bash
python scripts/annotate.py --input examples/input.json --mock
python scripts/annotate.py --input examples/input.json            # needs DASHSCOPE_API_KEY
```

## Configuration

All limits are caller-supplied; nothing is hidden in the prompt:

| Key | Meaning |
|---|---|
| `types` | allowed error families (`grammar`, `word`) |
| `min_words` | transcripts shorter than this are skipped |
| `min_confidence` | drop low-certainty items |
| `max_items` | total cap |
| `max_per_type` | per-family cap, so one repeated mistake cannot fill the list |

The defaults in `scripts/annotate.py` are example values for this repository.

## Boundaries

- No database access, no persistence, no user profile.
- No scene persona, no topic bank, no scoring weights.
- No pronunciation or audio processing: input is text only.
- Whole-sentence rewriting is out of scope.

## Known limitations

- Evidence matching is string-based; if ASR drops a word the item is lost.
- `--mock` only knows a handful of textbook patterns; it exists for deterministic tests.
- Live mode depends on the endpoint returning valid JSON; malformed output is rejected
  rather than repaired.

## License

Apache-2.0. See the repository `LICENSE` and `NOTICE`.
